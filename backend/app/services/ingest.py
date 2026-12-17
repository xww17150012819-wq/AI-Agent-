import hashlib
import re
import shutil
import subprocess
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import Document, DocumentChunk, GraphEdgeSource, GraphNodeSource, IngestJob
from app.core.config import settings
from app.providers.models import model_provider
from app.providers.object_store import get_object_store
from app.providers.search import elasticsearch_store
from app.services.graph_extract import build_document_graph


SOFFICE_CANDIDATES = (
    "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    "/usr/local/bin/soffice",
    "/opt/homebrew/bin/soffice",
    "/Users/wenwen/.cache/codex-runtimes/codex-primary-runtime/dependencies/bin/override/soffice",
)
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
_ocr_lock = threading.Lock()


@lru_cache(maxsize=1)
def _ocr_engine():
    try:
        from rapidocr import RapidOCR
    except ImportError as exc:
        raise ValueError("OCR 已启用，但 RapidOCR 运行组件尚未安装") from exc
    return RapidOCR()


def _ocr_image(image) -> str:
    if not settings.ocr_enabled:
        raise ValueError("文件没有可提取的文字层，当前 OCR 未启用")
    with _ocr_lock:
        result = _ocr_engine()(image)
    texts = list(getattr(result, "txts", None) or [])
    scores = list(getattr(result, "scores", None) or [])
    accepted = [text.strip() for index, text in enumerate(texts)
                if text and (index >= len(scores) or float(scores[index]) >= 0.45)]
    return "\n".join(accepted)


def _ocr_pdf_page(path: Path, page_index: int) -> str:
    try:
        import pymupdf
    except ImportError as exc:
        raise ValueError("OCR 已启用，但 PDF 渲染组件 PyMuPDF 尚未安装") from exc
    document = pymupdf.open(str(path))
    try:
        page = document.load_page(page_index)
        scale = max(1.0, settings.ocr_render_dpi / 72)
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
        return _ocr_image(pixmap.tobytes("png"))
    finally:
        document.close()


def _find_soffice() -> str | None:
    discovered = shutil.which("soffice") or shutil.which("libreoffice")
    if discovered:
        return discovered
    return next((candidate for candidate in SOFFICE_CANDIDATES if Path(candidate).is_file()), None)


def _convert_legacy_doc(source: Path, output_dir: Path) -> Path:
    """Convert a binary Word .doc file to docx in an isolated LibreOffice profile."""
    executable = _find_soffice()
    if not executable:
        raise ValueError("旧版 Word（.doc）需要 LibreOffice 转换服务，当前服务器未安装或未配置")
    profile_dir = output_dir / "libreoffice-profile"
    profile_dir.mkdir(parents=True, exist_ok=True)
    command = [
        executable,
        "--headless",
        "--nologo",
        "--nodefault",
        "--nolockcheck",
        f"-env:UserInstallation={profile_dir.resolve().as_uri()}",
        "--convert-to",
        "docx",
        "--outdir",
        str(output_dir),
        str(source),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120, check=False)
    except subprocess.TimeoutExpired as exc:
        raise ValueError("旧版 Word（.doc）转换超时，请检查文件是否损坏") from exc
    converted = output_dir / f"{source.stem}.docx"
    if result.returncode != 0 or not converted.is_file():
        detail = (result.stderr or result.stdout or "未生成 docx 文件").strip()
        raise ValueError(f"旧版 Word（.doc）转换失败：{detail[:300]}")
    return converted


def extract_text(path: Path, mime_type: str) -> str:
    """Extract real text from supported enterprise document formats."""
    if path.suffix.lower() == ".doc":
        with tempfile.TemporaryDirectory(prefix="kh-doc-convert-") as temp_dir:
            converted = _convert_legacy_doc(path, Path(temp_dir))
            return extract_text(converted, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    if path.suffix.lower() in {".txt", ".md", ".markdown", ".csv"}:
        return path.read_text(encoding="utf-8", errors="ignore")
    if path.suffix.lower() in IMAGE_SUFFIXES:
        text = _ocr_image(str(path))
        if not text.strip():
            raise ValueError("图片 OCR 未识别到有效文字")
        return text
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader
        pages = []
        for number, page in enumerate(PdfReader(str(path)).pages, 1):
            text = (page.extract_text() or "").strip()
            if len(re.sub(r"\s+", "", text)) < settings.ocr_min_text_chars:
                ocr_text = _ocr_pdf_page(path, number - 1)
                if ocr_text.strip():
                    text = ocr_text.strip()
            if text:
                pages.append(f"[第{number}页]\n{text}")
        if not pages:
            raise ValueError("PDF OCR 未识别到有效文字，请检查扫描质量")
        return "\n\n".join(pages)
    if path.suffix.lower() == ".docx":
        from docx import Document as WordDocument
        doc = WordDocument(str(path))
        blocks = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                values = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                if any(values):
                    blocks.append(" | ".join(values))
        if not blocks:
            raise ValueError("Word 文档没有可提取的正文")
        return "\n".join(blocks)
    if path.suffix.lower() == ".xlsx":
        from openpyxl import load_workbook
        workbook = load_workbook(path, read_only=True, data_only=True)
        blocks = []
        for sheet in workbook.worksheets:
            blocks.append(f"[工作表：{sheet.title}]")
            for row in sheet.iter_rows(values_only=True):
                values = [str(value).strip() if value is not None else "" for value in row]
                if any(values):
                    blocks.append(" | ".join(values))
        return "\n".join(blocks)
    if path.suffix.lower() == ".pptx":
        from pptx import Presentation
        deck = Presentation(str(path))
        blocks = []
        for index, slide in enumerate(deck.slides, 1):
            texts = [shape.text.strip() for shape in slide.shapes if hasattr(shape, "text") and shape.text.strip()]
            if texts:
                blocks.append(f"[第{index}页]\n" + "\n".join(texts))
        return "\n\n".join(blocks)
    raise ValueError(f"暂不支持解析该文件格式：{path.suffix or mime_type}")


def split_text(text: str, target_chars: int = 1200, overlap: int = 160) -> list[str]:
    normalized = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not normalized:
        return []
    chunks: list[str] = []
    start = 0
    while start < len(normalized):
        end = min(len(normalized), start + target_chars)
        if end < len(normalized):
            boundary = max(normalized.rfind("\n", start, end), normalized.rfind("。", start, end))
            if boundary > start + target_chars // 2:
                end = boundary + 1
        chunks.append(normalized[start:end])
        if end >= len(normalized):
            break
        start = max(start + 1, end - overlap)
    return chunks


def process_document(db: Session, document_id: str, job_id: str) -> None:
    doc = db.get(Document, document_id)
    job = db.get(IngestJob, job_id)
    if not doc or not job:
        return
    try:
        doc.status = job.status = "PARSING"
        job.current_stage, job.progress = "PARSING", 20
        db.commit()
        text = extract_text(get_object_store().local_path(doc.object_uri), doc.mime_type)
        doc.status = job.status = "CHUNKING"
        job.current_stage, job.progress = "CHUNKING", 50
        db.commit()
        contents = split_text(text)
        if not contents:
            raise ValueError("文档解析结果为空，不能建立索引")
        # A retry/rebuild must replace stale chunks and their graph evidence atomically.
        db.query(GraphEdgeSource).filter(GraphEdgeSource.doc_id == doc.id).delete(synchronize_session=False)
        db.query(GraphNodeSource).filter(GraphNodeSource.doc_id == doc.id).delete(synchronize_session=False)
        db.query(DocumentChunk).filter(DocumentChunk.doc_id == doc.id).delete(synchronize_session=False)
        db.flush()
        vectors = [None] * len(contents)
        if doc.process_chunking:
            doc.status = job.status = "EMBEDDING"
            job.current_stage, job.progress = "EMBEDDING", 66
            db.commit()
        if doc.process_chunking and settings.model_enabled and contents:
            try:
                vectors = model_provider.embed(contents)
            except Exception:
                # Text indexing and graph extraction remain usable while the model service is unavailable.
                vectors = [None] * len(contents)
        created_chunks: list[DocumentChunk] = []
        for index, (content, vector) in enumerate(zip(contents, vectors)):
            chunk = DocumentChunk(
                tenant_id=doc.tenant_id,
                doc_id=doc.id,
                version_no=doc.current_version,
                chunk_no=index,
                text_content=content,
                text_hash=hashlib.sha256(content.encode()).hexdigest(),
                token_count=max(1, len(content) // 2),
                embedding_model=settings.embedding_model if vector is not None else None,
                embedding_vector=vector,
            )
            db.add(chunk)
            db.flush()
            created_chunks.append(chunk)
            if doc.process_chunking and settings.search_backend == "elasticsearch":
                payload = {"chunk_id": chunk.id, "tenant_id": doc.tenant_id, "doc_id": doc.id,
                           "title": doc.title, "content": content, "scope_type": doc.scope_type,
                           "org_id": doc.org_id, "project_id": doc.project_id, "category": doc.category,
                           "content_hash": chunk.text_hash, "embedding_model": settings.embedding_model,
                           "created_at": chunk.created_at.isoformat(), "updated_at": chunk.updated_at.isoformat()}
                if vector is not None:
                    payload["content_vector"] = vector
                elasticsearch_store.index_chunk(chunk.id, payload)
        if doc.process_graph:
            doc.status = job.status = "GRAPH_EXTRACTING"
            job.current_stage, job.progress = "GRAPH_EXTRACTING", 82
            db.flush()
            build_document_graph(db, doc, created_chunks)
        if doc.process_chunking:
            doc.status = job.status = "INDEXING"
            job.current_stage, job.progress = "INDEXING", 94
            db.flush()
        doc.status = job.status = "READY"
        job.current_stage, job.progress = "READY", 100
        db.commit()
    except Exception as exc:
        db.rollback()
        doc = db.get(Document, document_id)
        job = db.get(IngestJob, job_id)
        if doc and job:
            doc.status = job.status = "FAILED"
            job.current_stage = "FAILED"
            job.error_message = str(exc)[:2000]
            db.commit()
