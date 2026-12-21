"""Tests for PDF/DOCX loaders, DB-persisted upload, and Web UI demo RBAC isolation."""

from dataclasses import replace
import io
from pathlib import Path

from docx import Document as DocxFile
from fastapi.testclient import TestClient
from pypdf import PdfWriter
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.exceptions import DocumentReadError, EmptyDocumentError
from app.db.base import Base
from app.db.models import Document, DocumentAccessGrant
from app.ingestion.loader import DocumentLoaderFactory, load_document
from app.rag.service import get_llm
from main import create_app


def _make_docx_bytes(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    doc = DocxFile()
    for p in paragraphs:
        doc.add_paragraph(p)
    if table_rows:
        tbl = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_i, row in enumerate(table_rows):
            for c_i, val in enumerate(row):
                tbl.rows[r_i].cells[c_i].text = val
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_docx_loader_extracts_paragraphs_and_tables(tmp_path: Path) -> None:
    docx_file = tmp_path / "policy.docx"
    docx_file.write_bytes(
        _make_docx_bytes(
            ["Quy chế bảo mật ABC Corporation."],
            [["Mức độ", "Quyền đọc"], ["Confidential", "Phòng HR"]],
        )
    )

    loaded = load_document(docx_file, factory=DocumentLoaderFactory.with_office_formats())
    assert loaded.file_extension == ".docx"
    assert "Quy chế bảo mật ABC Corporation." in loaded.content
    assert "Confidential | Phòng HR" in loaded.content


def test_docx_and_pdf_empty_files_raise_empty_document(tmp_path: Path) -> None:
    empty_docx = tmp_path / "empty.docx"
    empty_docx.write_bytes(_make_docx_bytes([]))
    with pytest.raises(EmptyDocumentError):
        load_document(empty_docx, factory=DocumentLoaderFactory.with_office_formats())

    blank_pdf = tmp_path / "blank.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with blank_pdf.open("wb") as f:
        writer.write(f)
    with pytest.raises(EmptyDocumentError):
        load_document(blank_pdf, factory=DocumentLoaderFactory.with_office_formats())


def test_corrupt_pdf_raises_document_read_error(tmp_path: Path) -> None:
    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"%PDF-corrupt-binary-data")
    with pytest.raises(DocumentReadError):
        load_document(bad_pdf, factory=DocumentLoaderFactory.with_office_formats())


def test_upload_docx_with_enable_office_formats_and_persist_to_db(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    fake_settings = replace(settings, database_url="sqlite+pysqlite:///:memory:")
    monkeypatch.setattr("app.api.routes.settings", fake_settings)
    monkeypatch.setattr("app.api.routes.get_session_factory", lambda: SessionLocal)
    monkeypatch.setattr(
        "app.api.routes.create_embedding_provider",
        lambda: type("_FakeEmbedder", (), {"embed": lambda _s, texts: [[0.1, 0.2, 0.3] for _ in texts]})(),
    )

    client = TestClient(create_app())
    docx_bytes = _make_docx_bytes(["Tài liệu mật phòng nhân sự ABC Corporation về thưởng Tết."])

    resp = client.post(
        "/api/v1/ingestion/upload",
        files={
            "file": (
                "hr_bonus.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={
            "enable_office_formats": "true",
            "persist_to_db": "true",
            "tenant_slug": "abc-corp",
            "classification": "confidential",
            "department": "hr",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["persisted_to_db"] is True
    assert body["classification"] == "confidential"
    assert body["document_id"] is not None

    with SessionLocal() as session:
        docs = session.execute(select(Document)).scalars().all()
        grants = session.execute(select(DocumentAccessGrant)).scalars().all()
        assert len(docs) == 1
        assert docs[0].source_file == "hr_bonus.docx"
        assert len(grants) == 1
        assert (grants[0].subject_type, grants[0].subject_value, grants[0].permission) == ("department", "hr", "read")

    # Unsupported extension like .exe is still rejected even when enable_office_formats=true
    exe_resp = client.post(
        "/api/v1/ingestion/upload",
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
        data={"enable_office_formats": "true"},
    )
    assert exe_resp.status_code == 415
    engine.dispose()


def test_demo_profiles_and_rbac_headers_behavior(monkeypatch: pytest.MonkeyPatch) -> None:
    app = create_app()
    app.dependency_overrides[get_llm] = lambda: type(
        "_DummyLLM", (), {"generate": lambda *_a, **_kw: '{"claims": []}'}
    )()
    client = TestClient(app)

    prof_resp = client.get("/api/v1/rag/demo-profiles")
    assert prof_resp.status_code == 200
    ids = {p["id"] for p in prof_resp.json()}
    assert {"sales_viewer", "hr_viewer", "abc_admin", "other_tenant_admin"}.issubset(ids)

    # Cross-tenant demo header is blocked cleanly (insufficient_evidence, 0 evidence)
    cross_resp = client.post(
        "/api/v1/rag/ask",
        headers={"X-Demo-Tenant": "other-corp", "X-Demo-Role": "admin"},
        json={"question": "Nhân sự chính thức được bao nhiêu ngày nghỉ phép năm?"},
    )
    assert cross_resp.status_code == 200
    assert cross_resp.json()["status"] == "insufficient_evidence"
    assert cross_resp.json()["retrieved_evidence"] == []

    # Invalid demo role rejected with 403
    bad_role = client.post(
        "/api/v1/rag/ask",
        headers={"X-Demo-Tenant": "abc-corp", "X-Demo-Role": "superroot"},
        json={"question": "nghỉ phép"},
    )
    assert bad_role.status_code == 403

    # When AUTH_ENABLED=true, demo headers are ignored and JWT is strictly required (401)
    secured = replace(settings, auth_enabled=True, jwt_secret_key="test-only-super-secret-key-at-least-32-chars!")
    monkeypatch.setattr("app.rag.service.settings", secured)
    auth_resp = client.post(
        "/api/v1/rag/ask",
        headers={"X-Demo-Tenant": "abc-corp", "X-Demo-Role": "admin"},
        json={"question": "nghỉ phép"},
    )
    assert auth_resp.status_code == 401
