from pathlib import Path
from types import SimpleNamespace

from app.services import ingest
from app.services.ingest import split_text


def test_split_text_preserves_content_order():
    source = "第一段。\n" + "内容" * 1000 + "\n最后一段。"
    chunks = split_text(source, target_chars=300, overlap=20)
    assert len(chunks) > 2
    assert chunks[0].startswith("第一段")
    assert chunks[-1].endswith("最后一段。")


def test_split_text_empty():
    assert split_text("  \n ") == []


def test_convert_legacy_doc_uses_headless_libreoffice(tmp_path, monkeypatch):
    source = tmp_path / "旧版制度.doc"
    source.write_bytes(b"legacy-word")
    monkeypatch.setattr(ingest, "_find_soffice", lambda: "/mock/soffice")

    def fake_run(command, **kwargs):
        assert "--headless" in command
        assert "--convert-to" in command
        (tmp_path / "旧版制度.docx").write_bytes(b"converted")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(ingest.subprocess, "run", fake_run)
    converted = ingest._convert_legacy_doc(source, tmp_path)
    assert converted == Path(tmp_path / "旧版制度.docx")


def test_convert_legacy_doc_reports_missing_converter(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "_find_soffice", lambda: None)
    source = tmp_path / "旧版制度.doc"
    source.write_bytes(b"legacy-word")
    try:
        ingest._convert_legacy_doc(source, tmp_path)
    except ValueError as exc:
        assert "LibreOffice" in str(exc)
    else:
        raise AssertionError("missing converter should fail clearly")


def test_image_ocr_filters_low_confidence(monkeypatch):
    class FakeResult:
        txts = ("承包方资质审查", "模糊噪声")
        scores = (0.96, 0.12)

    class FakeEngine:
        def __call__(self, image):
            return FakeResult()

    monkeypatch.setattr(ingest, "_ocr_engine", lambda: FakeEngine())
    assert ingest._ocr_image("scan.png") == "承包方资质审查"
