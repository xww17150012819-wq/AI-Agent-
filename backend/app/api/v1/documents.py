import hashlib
import json
import mimetypes
import re
import tempfile
from pathlib import Path
from zipfile import ZipFile

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import current_user, document_allowed, document_scope_query
from app.core.config import settings
from app.db.session import SessionLocal, get_db
from app.models import (Document, DocumentChunk, GraphEdge, GraphEdgeSource, GraphNode,
                        GraphNodeSource, IngestJob, Organization, Project, User, UserPermission)
from app.services.ingest import extract_text, process_document
from app.services.graph_extract import remove_document_graph
from app.providers.object_store import get_object_store
from app.providers.models import model_provider
from app.providers.search import elasticsearch_store


router = APIRouter(prefix="/documents", tags=["知识写入"])

CATEGORIES = ["招投标", "财务", "人力", "营销", "产品", "技术"]
CATEGORY_TERMS = {
    "招投标": ("招标", "投标", "中标", "评标", "采购", "报价"),
    "财务": ("财务", "预算", "报销", "发票", "资金", "会计", "付款"),
    "人力": ("人力", "员工", "招聘", "培训", "绩效", "薪酬", "考勤"),
    "营销": ("营销", "客户", "市场", "销售", "合同", "商机"),
    "产品": ("产品", "功能", "需求", "用户手册", "版本", "平台"),
    "技术": ("技术", "系统", "设备", "接口", "算法", "故障", "巡检", "运维"),
}


def _json_result(content: str) -> dict:
    content = re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.I)
    match = re.search(r"\{.*\}", content, re.S)
    return json.loads(match.group(0)) if match else {}


def _category_by_terms(text: str) -> tuple[str, int]:
    scores = {category: sum(text.count(term) for term in terms) for category, terms in CATEGORY_TERMS.items()}
    category = max(scores, key=scores.get)
    return category, scores[category]


def _allowed_projects(db: Session, user: User) -> list[Project]:
    query = db.query(Project).filter(Project.tenant_id == user.tenant_id, Project.status == "active")
    if user.role == "admin":
        return query.all()
    grant = db.query(UserPermission).filter(
        UserPermission.tenant_id == user.tenant_id, UserPermission.user_id == user.id
    ).first()
    if not grant or grant.access_level == "none":
        return []
    if grant.access_level in {"system", "company"}:
        return query.all()
    return query.filter(Project.id.in_(grant.project_ids or [])).all()


def _project_terms(project: Project) -> set[str]:
    name = project.name.strip()
    compact = re.sub(r"[\s\-_—（）()]+", "", name)
    short = re.sub(r"(?:建设)?项目$", "", compact)
    terms = {name, compact, short, project.code or ""}
    return {term.lower() for term in terms if len(term) >= 2}


def _history_recommendation(db: Session, user: User, projects: list[Project]) -> dict:
    """Use the uploader's previous metadata as a soft prior, never as a permission grant."""
    rows = db.query(Document).filter(
        Document.tenant_id == user.tenant_id, Document.created_by == user.id
    ).order_by(Document.created_at.desc()).limit(50).all()
    if not rows:
        return {}
    from collections import Counter
    scopes = Counter(row.scope_type for row in rows)
    categories = Counter(row.category for row in rows if row.category)
    project_counts = Counter(row.project_id for row in rows if row.project_id)
    allowed_ids = {row.id for row in projects}
    project_id = next((pid for pid, _ in project_counts.most_common() if pid in allowed_ids), None)
    return {
        "scope_type": scopes.most_common(1)[0][0] if scopes else None,
        "category": categories.most_common(1)[0][0] if categories else None,
        "project_id": project_id,
    }


@router.post("/recommend-metadata")
def recommend_metadata(file: UploadFile = File(...), db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    """Recommend editable ownership metadata from account scope and document content."""
    suffix = Path(file.filename or "material.txt").suffix.lower()
    raw = file.file.read(12 * 1024 * 1024 + 1)
    if len(raw) > 12 * 1024 * 1024:
        raise HTTPException(413, "智能识别仅分析文件前 12 MB，请先手动选择归属")
    text = ""
    temp_name = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as target:
            target.write(raw)
            temp_name = target.name
        try:
            text = extract_text(Path(temp_name), file.content_type or "application/octet-stream")[:24000]
        except Exception:
            text = ""
    finally:
        if temp_name:
            Path(temp_name).unlink(missing_ok=True)

    material = f"{Path(file.filename or '').stem}\n{text}"
    organizations = db.query(Organization).filter(
        Organization.tenant_id == user.tenant_id, Organization.status == "active"
    ).all()
    projects = _allowed_projects(db, user)
    grant = db.query(UserPermission).filter(
        UserPermission.tenant_id == user.tenant_id, UserPermission.user_id == user.id
    ).first()
    history = _history_recommendation(db, user, projects)
    selected_project = None
    ranked_projects = sorted(
        ((sum(material.lower().count(term) for term in _project_terms(project)), project)
         for project in projects),
        key=lambda item: item[0], reverse=True,
    )
    # An explicit project grant is the strongest account-level signal. A user
    # restricted to one project should not be recommended company scope.
    if grant and grant.access_level == "project" and len(projects) == 1:
        selected_project = projects[0]
    elif grant and grant.access_level == "project" and history.get("project_id"):
        selected_project = next((row for row in projects if row.id == history["project_id"]), None)
    elif ranked_projects and ranked_projects[0][0] > 0:
        selected_project = ranked_projects[0][1]
    elif len(projects) == 1:
        selected_project = projects[0]

    category, category_hits = _category_by_terms(material)
    if category_hits == 0 and history.get("category") in CATEGORIES:
        category = history["category"]
    recommendation = {
        "scope_type": "project" if selected_project else "company",
        "org_id": selected_project.org_id if selected_project else None,
        "project_id": selected_project.id if selected_project else None,
        "category": category,
        "access_level": "internal",
        "confidence": 0.88 if selected_project and category_hits else 0.68 if selected_project or category_hits else 0.45,
        "reason": "结合账号权限、历史写入习惯与材料内容推荐，可继续手动修改。",
    }

    # Harness selects only from governed IDs. Its output can refine the rules but
    # can never grant a project that the current account cannot access.
    if settings.model_enabled and material.strip():
        candidates = [{"id": row.id, "name": row.name, "org_id": row.org_id} for row in projects]
        prompt = f"""根据账号信息、候选项目和材料摘要推荐知识归属。只返回 JSON。
格式：{{"scope_type":"company|project","project_id":null,"org_id":null,"category":"招投标|财务|人力|营销|产品|技术","confidence":0.0,"reason":"简短理由"}}
账号：姓名={user.display_name}，部门={user.department}，角色={user.role}，权限级别={grant.access_level if grant else 'project'}
历史写入偏好：{json.dumps(history, ensure_ascii=False)}
候选项目（project_id 只能从这里选择）：{json.dumps(candidates, ensure_ascii=False)}
候选组织：{json.dumps([{"id": row.id, "name": row.name} for row in organizations], ensure_ascii=False)}
材料：{material[:12000]}"""
        try:
            inferred = _json_result(model_provider.complete([
                {"role": "system", "content": "你是企业知识归属分类器，只能从给定候选值中选择。"},
                {"role": "user", "content": prompt},
            ], task_type="metadata_recommend"))
            valid_projects = {row.id: row for row in projects}
            valid_orgs = {row.id for row in organizations}
            project = valid_projects.get(str(inferred.get("project_id") or ""))
            inferred_scope = inferred.get("scope_type")
            if inferred_scope == "project" and project:
                recommendation.update(scope_type="project", project_id=project.id, org_id=project.org_id)
            elif inferred_scope == "company":
                org_id = str(inferred.get("org_id") or "")
                recommendation.update(scope_type="company", project_id=None,
                                      org_id=org_id if org_id in valid_orgs else recommendation["org_id"])
            if inferred.get("category") in CATEGORIES:
                recommendation["category"] = inferred["category"]
            recommendation["confidence"] = min(0.99, max(0.0, float(inferred.get("confidence", recommendation["confidence"]))))
            recommendation["reason"] = str(inferred.get("reason") or recommendation["reason"])[:160]
        except Exception:
            pass

    if not recommendation["org_id"]:
        department_match = next((row for row in organizations if row.name in user.department or user.department in row.name), None)
        if department_match:
            recommendation["org_id"] = department_match.id
        elif len(organizations) == 1:
            recommendation["org_id"] = organizations[0].id
    return recommendation


def process_in_background(doc_id: str, job_id: str):
    db = SessionLocal()
    try:
        process_document(db, doc_id, job_id)
    finally:
        db.close()


@router.post("", status_code=202)
def upload_document(background: BackgroundTasks, file: UploadFile = File(...), scope_type: str = Form("company"),
                    org_id: str = Form("bozhi-new-energy"), project_id: str | None = Form(None),
                    category: str = Form("未分类"), access_level: str = Form("internal"),
                    process_chunking: bool = Form(True), process_graph: bool = Form(True),
                    db: Session = Depends(get_db), user: User = Depends(current_user)):
    if scope_type not in {"company", "project"} or (scope_type == "project" and not project_id):
        raise HTTPException(422, "项目级文档必须选择项目")
    if not org_id:
        raise HTTPException(422, "必须选择所属组织")
    if access_level not in {"internal", "restricted", "public"}:
        raise HTTPException(422, "访问权限不合法")
    if not process_chunking and not process_graph:
        raise HTTPException(422, "语义分块和知识图谱至少选择一项")
    hasher, size = hashlib.sha256(), 0
    temp_path = Path(settings.file_storage_path) / f"upload-{hashlib.md5(file.filename.encode()).hexdigest()}"
    with temp_path.open("wb") as target:
        while chunk := file.file.read(1024 * 1024):
            size += len(chunk)
            if size > settings.max_upload_mb * 1024 * 1024:
                target.close()
                temp_path.unlink(missing_ok=True)
                raise HTTPException(413, "文件超过大小限制")
            hasher.update(chunk)
            target.write(chunk)
    digest = hasher.hexdigest()
    mode_key = f"chunk-{int(process_chunking)}:graph-{int(process_graph)}"
    dedupe_key = f"{digest}:{scope_type}:{org_id}:{project_id or '-'}:{mode_key}"
    existing = db.query(Document).filter(Document.tenant_id == user.tenant_id, Document.dedupe_key == dedupe_key).first()
    if existing:
        temp_path.unlink(missing_ok=True)
        if existing.status == "FAILED":
            existing.status = "QUEUED"
            retry_job = IngestJob(tenant_id=user.tenant_id, doc_id=existing.id, status="QUEUED")
            db.add(retry_job)
            db.commit()
            if settings.task_mode == "celery":
                from app.tasks.ingest import process_document_task
                process_document_task.delay(existing.id, retry_job.id)
            else:
                background.add_task(process_in_background, existing.id, retry_job.id)
            return {"document_id": existing.id, "job_id": retry_job.id, "status": "QUEUED",
                    "duplicate": False, "retried": True}
        return {"document_id": existing.id, "job_id": None, "status": existing.status, "duplicate": True}
    doc = Document(tenant_id=user.tenant_id, title=Path(file.filename).stem, file_name=file.filename,
                   mime_type=file.content_type or "application/octet-stream", size_bytes=size, content_hash=digest,
                   dedupe_key=dedupe_key, object_uri="", scope_type=scope_type, org_id=org_id,
                   project_id=project_id, category=category, access_level=access_level,
                   process_chunking=process_chunking, process_graph=process_graph,
                   status="QUEUED", created_by=user.id)
    db.add(doc)
    db.flush()
    object_name = f"{user.tenant_id}/{doc.id}/{file.filename}"
    with temp_path.open("rb") as source:
        doc.object_uri = get_object_store().put(object_name, source, size, doc.mime_type)
    temp_path.unlink(missing_ok=True)
    job = IngestJob(tenant_id=user.tenant_id, doc_id=doc.id)
    db.add(job)
    db.commit()
    if settings.task_mode == "celery":
        from app.tasks.ingest import process_document_task
        task = process_document_task.delay(doc.id, job.id)
        job = db.get(IngestJob, job.id)
        job.current_stage = f"QUEUED:{task.id}"
        db.commit()
    else:
        background.add_task(process_in_background, doc.id, job.id)
    return {"document_id": doc.id, "job_id": job.id, "status": "QUEUED", "duplicate": False}


@router.get("")
def list_documents(page: int = 1, page_size: int = 20, status: str | None = None,
                   db: Session = Depends(get_db), user: User = Depends(current_user)):
    query = document_scope_query(db, user)
    if status:
        query = query.filter(Document.status == status)
    total = query.count()
    rows = query.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(min(page_size, 100)).all()
    return {"page": page, "page_size": page_size, "total": total, "items": [serialize_doc(row) for row in rows]}


@router.get("/{doc_id}")
def get_document(doc_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = db.get(Document, doc_id)
    if not document_allowed(db, user, doc):
        raise HTTPException(404, "文档不存在")
    result = serialize_doc(doc)
    result["chunks"] = db.query(DocumentChunk).filter(DocumentChunk.doc_id == doc.id).count()
    return result


@router.get("/{doc_id}/chunks")
def list_document_chunks(doc_id: str, page: int = 1, page_size: int = 20,
                         db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = db.get(Document, doc_id)
    if not document_allowed(db, user, doc):
        raise HTTPException(404, "文档不存在")
    query = db.query(DocumentChunk).filter(DocumentChunk.doc_id == doc.id)
    total = query.count()
    rows = query.order_by(DocumentChunk.chunk_no).offset((page - 1) * page_size).limit(min(page_size, 100)).all()
    return {"page": page, "page_size": page_size, "total": total, "items": [
        {"id": row.id, "chunk_no": row.chunk_no, "text_content": row.text_content,
         "token_count": row.token_count, "page_from": row.page_from, "page_to": row.page_to,
         "index_status": row.index_status, "embedding_status": "READY" if row.embedding_vector else "NOT_GENERATED",
         "embedding_model": row.embedding_model, "embedding_dimensions": len(row.embedding_vector or []),
         "embedding_preview": (row.embedding_vector or [])[:12]}
        for row in rows
    ]}


@router.get("/{doc_id}/original")
def get_original(doc_id: str, download: bool = False, db: Session = Depends(get_db),
                 user: User = Depends(current_user)):
    doc = db.get(Document, doc_id)
    if not document_allowed(db, user, doc):
        raise HTTPException(404, "文档不存在")
    path = get_object_store().local_path(doc.object_uri)
    if not path.exists():
        raise HTTPException(404, "原文文件不存在")
    disposition = "attachment" if download else "inline"
    return FileResponse(path, media_type=doc.mime_type, filename=doc.file_name,
                        content_disposition_type=disposition)


def document_image_entries(doc: Document) -> list[str]:
    if Path(doc.file_name).suffix.lower() != ".docx":
        return []
    path = get_object_store().local_path(doc.object_uri)
    with ZipFile(path) as archive:
        return sorted(name for name in archive.namelist() if name.startswith("word/media/") and not name.endswith("/"))


@router.get("/{doc_id}/images")
def list_document_images(doc_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = db.get(Document, doc_id)
    if not document_allowed(db, user, doc):
        raise HTTPException(404, "文档不存在")
    entries = document_image_entries(doc)
    return {"total": len(entries), "items": [{"index": index, "name": Path(name).name,
             "url": f"/api/v1/documents/{doc.id}/images/{index}"} for index, name in enumerate(entries)]}


@router.get("/{doc_id}/images/{image_index}")
def get_document_image(doc_id: str, image_index: int, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    doc = db.get(Document, doc_id)
    if not document_allowed(db, user, doc):
        raise HTTPException(404, "文档不存在")
    entries = document_image_entries(doc)
    if image_index < 0 or image_index >= len(entries):
        raise HTTPException(404, "文档图片不存在")
    path = get_object_store().local_path(doc.object_uri)
    with ZipFile(path) as archive:
        content = archive.read(entries[image_index])
    from fastapi.responses import Response
    media_type = mimetypes.guess_type(entries[image_index])[0] or "application/octet-stream"
    return Response(content=content, media_type=media_type,
                    headers={"Cache-Control": "private, max-age=3600"})


@router.get("/{doc_id}/graph")
def get_document_graph(doc_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = db.get(Document, doc_id)
    if not document_allowed(db, user, doc):
        raise HTTPException(404, "文档不存在")
    node_sources = db.query(GraphNodeSource).filter(GraphNodeSource.doc_id == doc.id).all()
    edge_sources = db.query(GraphEdgeSource).filter(GraphEdgeSource.doc_id == doc.id).all()
    nodes = [db.get(GraphNode, source.node_id) for source in node_sources]
    edges = [db.get(GraphEdge, source.edge_id) for source in edge_sources]
    unique_nodes = {node.id: node for node in nodes if node and node.tenant_id == user.tenant_id}
    unique_edges = {edge.id: edge for edge in edges if edge and edge.tenant_id == user.tenant_id}
    return {
        "nodes": [{"id": node.id, "name": node.canonical_name, "type": node.entity_type,
                   "description": node.description, "properties": node.properties_json,
                   "source_count": node.source_count}
                  for node in unique_nodes.values()],
        "edges": [{"id": edge.id, "source": edge.src_node_id, "target": edge.tgt_node_id,
                   "type": edge.relation_type, "description": edge.description,
                   "properties": edge.properties_json,
                   "confidence": edge.confidence} for edge in unique_edges.values()],
        "evidence_count": len(node_sources) + len(edge_sources),
    }


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    doc = db.get(Document, doc_id)
    if not document_allowed(db, user, doc):
        raise HTTPException(404, "文档不存在")
    get_object_store().delete(doc.object_uri)
    if settings.search_backend == "elasticsearch":
        elasticsearch_store.delete_document(doc.tenant_id, doc.id)
    remove_document_graph(db, doc)
    db.delete(doc)
    db.commit()


def serialize_doc(doc: Document) -> dict:
    return {"id": doc.id, "title": doc.title, "file_name": doc.file_name, "mime_type": doc.mime_type,
            "size_bytes": doc.size_bytes, "content_hash": doc.content_hash, "scope_type": doc.scope_type,
            "org_id": doc.org_id, "project_id": doc.project_id, "category": doc.category,
            "access_level": doc.access_level, "status": doc.status,
            "process_chunking": doc.process_chunking, "process_graph": doc.process_graph,
            "created_at": doc.created_at.isoformat()}


jobs_router = APIRouter(prefix="/ingest-jobs", tags=["写入任务"])


@jobs_router.get("/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    job = db.get(IngestJob, job_id)
    if not job or job.tenant_id != user.tenant_id:
        raise HTTPException(404, "任务不存在")
    return {"id": job.id, "document_id": job.doc_id, "status": job.status, "progress": job.progress,
            "current_stage": job.current_stage, "error_message": job.error_message}


@jobs_router.post("/{job_id}/retry", status_code=202)
def retry_job(job_id: str, background: BackgroundTasks, db: Session = Depends(get_db),
              user: User = Depends(current_user)):
    job = db.get(IngestJob, job_id)
    if not job or job.tenant_id != user.tenant_id:
        raise HTTPException(404, "任务不存在")
    if job.status not in {"FAILED", "READY"}:
        raise HTTPException(409, "任务正在处理中，不能重复提交")
    job.status, job.progress, job.current_stage, job.error_message = "QUEUED", 0, "QUEUED", None
    doc = db.get(Document, job.doc_id)
    doc.status = "QUEUED"
    db.commit()
    if settings.task_mode == "celery":
        from app.tasks.ingest import process_document_task
        process_document_task.delay(job.doc_id, job.id)
    else:
        background.add_task(process_in_background, job.doc_id, job.id)
    return {"id": job.id, "status": "QUEUED"}
