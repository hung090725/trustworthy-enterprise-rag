"""Phase 8 Frontend & Product UX + CRIT-02/CRIT-03 Security Regression tests."""

from dataclasses import replace
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.ai.ollama_client import LLMProvider
from app.core.config import settings
from app.core.security import AuthenticatedUser
from app.db.models import Base, Document, DocumentChunk, Tenant
from app.rag.service import ask_question
from main import app


def test_portal_ui_uses_strict_csp_external_js_and_xss_escaping() -> None:
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    csp = resp.headers.get("Content-Security-Policy", "")
    assert "script-src 'self';" in csp
    assert "script-src 'self' 'unsafe-inline'" not in csp

    legacy_resp = client.get("/legacy")
    assert legacy_resp.status_code == 200
    html = legacy_resp.text
    assert 'href="/static/styles.css' in html
    assert 'src="/static/app.js' in html
    assert "onclick=" not in html
    assert 'role="tablist"' in html
    assert 'role="tab"' in html
    assert 'id="tab-guide"' in html
    assert "Hướng dẫn sử dụng" in html
    assert 'id="bgUploadToggle"' in html
    assert 'id="ocrUploadToggle"' in html
    assert 'id="smartTooltip"' in html
    assert 'data-help="' in html

    assert client.get("/static/styles.css").status_code == 200

    js_resp = client.get("/static/app.js")
    assert js_resp.status_code == 200
    js = js_resp.text
    assert "function escapeHtml(" in js
    assert "renderErrorWithRetry(" in js
    assert "recordFeedback(" in js
    assert 'fetch("/api/v1/rag/eval/summary", { headers: authHeaders() })' in js
    assert 'fetch("/api/v1/rag/eval/history", { headers: authHeaders() })' in js


def test_crit02_jwt_uuid_tenant_resolves_db_candidates_for_real_login(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify real JWT user (tenant_id=UUID) resolves DB tenant & retrieves authorized chunks."""
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tenant_uuid = uuid.uuid4()
    with SessionLocal() as session:
        t = Tenant(id=tenant_uuid, slug="real-jwt-corp", name="Real JWT Corp")
        doc = Document(
            id=uuid.uuid4(),
            tenant_id=tenant_uuid,
            source_file="jwt_policy.txt",
            file_hash_sha256="d" * 64,
            classification="internal",
            status="indexed",
            original_char_count=45,
            cleaned_char_count=45,
            chunk_size=200,
            chunk_overlap=20,
        )
        session.add_all([t, doc])
        session.flush()
        session.add(
            DocumentChunk(
                id=uuid.uuid4(),
                tenant_id=tenant_uuid,
                document_id=doc.id,
                chunk_index=0,
                content="Nhân viên đăng nhập JWT được nghỉ 14 ngày phép.",
                start_position=0,
                end_position=45,
                content_sha256="e" * 64,
            )
        )
        session.commit()

    from app.rag import service as rag_service

    monkeypatch.setattr(rag_service, "settings", replace(settings, database_url="sqlite+pysqlite:///:memory:"))
    monkeypatch.setattr(rag_service, "get_session_factory", lambda: SessionLocal)

    class _StubLLM(LLMProvider):
        def generate(self, prompt: str, *, system: str = "", temperature: float = 0.1, json_mode: bool = False) -> str:
            if "14 ngày phép" in prompt:
                return (
                    '{"claims": [{"statement": "Được nghỉ 14 ngày phép.", '
                    '"evidence_id": "' + prompt.split("[EVIDENCE_ID=")[1].split(" ")[0] + '", '
                    '"quote": "14 ngày phép"}]}'
                )
            return '{"claims": []}'

    class _StubEmbedder:
        def embed(self, texts):
            return [[0.1] * 768 for _ in texts]

    jwt_user = AuthenticatedUser(user_id="u-jwt", tenant_id=str(tenant_uuid), role="employee", department="hr")
    res, hits, source = ask_question(
        question="nghỉ phép JWT",
        top_k=2,
        user=jwt_user,
        corpus=(),
        llm=_StubLLM(),
        use_db=True,
        embedder=_StubEmbedder(),
    )
    assert source == "postgresql_pgvector"
    assert len(hits) == 1
    assert res.status == "verified"
    engine.dispose()
