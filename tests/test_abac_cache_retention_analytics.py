"""Tests for ABAC attributes, Tenant/RBAC-safe Answer Cache, Retention Purge, and Admin Analytics."""

from dataclasses import replace
from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.ai.ollama_client import LLMProvider
from app.core.config import settings
from app.core.security import AuthenticatedUser, can_access_document, create_access_token
from app.db.models import Base, Document, Tenant
from app.rag.cache import TenantScopedAnswerCache, rag_answer_cache
from app.rag.service import ask_question
from app.retrieval.hybrid import EvidenceCandidate
from main import create_app


def test_abac_mfa_and_project_tag_enforcement() -> None:
    no_mfa_admin = AuthenticatedUser(user_id="u1", tenant_id="t1", role="viewer", mfa_verified=False)
    assert (
        can_access_document(
            no_mfa_admin,
            document_tenant_id="t1",
            document_classification="restricted",
            grants=(("user", "u1", "read"),),
        )
        is False
    )

    proj_user = AuthenticatedUser(user_id="u2", tenant_id="t1", role="employee", project_tags=("alpha",))
    assert (
        can_access_document(
            proj_user,
            document_tenant_id="t1",
            document_classification="internal",
            required_project_tag="beta",
        )
        is False
    )
    assert (
        can_access_document(
            proj_user,
            document_tenant_id="t1",
            document_classification="internal",
            required_project_tag="alpha",
        )
        is True
    )


def test_tenant_and_rbac_isolated_answer_cache() -> None:
    rag_answer_cache.invalidate_all()
    calls = {"n": 0}

    class _CountingLLM(LLMProvider):
        def generate(self, prompt: str, *, system: str = "", temperature: float = 0.1, json_mode: bool = False) -> str:
            calls["n"] += 1
            return '{"claims": [{"statement": "Nghỉ 12 ngày phép.", "evidence_id": "e1", "quote": "12 ngày phép năm"}]}'

    corpus = (
        EvidenceCandidate(
            evidence_id="e1",
            tenant_id="tenant-abc-demo",
            document_id="d1",
            source_file="hr.txt",
            chunk_index=0,
            content="Nhân sự chính thức được nghỉ 12 ngày phép năm.",
            start_position=0,
            end_position=46,
            classification="confidential",
            department="hr",
            grants=(("department", "hr", "read"),),
        ),
    )
    hr_user = AuthenticatedUser(user_id="u-hr", tenant_id="tenant-abc-demo", role="viewer", department="hr")
    sales_user = AuthenticatedUser(user_id="u-sales", tenant_id="tenant-abc-demo", role="viewer", department="sales")

    r1, _, _ = ask_question(question="nghỉ phép năm", top_k=1, user=hr_user, corpus=corpus, llm=_CountingLLM(), use_cache=True)
    r2, _, _ = ask_question(question="nghỉ phép năm", top_k=1, user=hr_user, corpus=corpus, llm=_CountingLLM(), use_cache=True)
    assert r1.status == "verified" and r2.status == "verified"
    assert calls["n"] == 1  # second HR call hit cache

    # Sales user MUST NOT receive HR's cached confidential answer
    r3, hits3, _ = ask_question(question="nghỉ phép năm", top_k=1, user=sales_user, corpus=corpus, llm=_CountingLLM(), use_cache=True)
    assert hits3 == []
    assert r3.status == "insufficient_evidence"


def test_admin_analytics_and_retention_purge(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tid = uuid.uuid4()
    with SessionLocal() as s:
        s.add(Tenant(id=tid, slug="ret-corp", name="Retention Corp"))
        s.add(
            Document(
                id=uuid.uuid4(),
                tenant_id=tid,
                source_file="old_deleted.txt",
                file_hash_sha256="b" * 64,
                classification="internal",
                status="indexed",
                original_char_count=10,
                cleaned_char_count=10,
                chunk_size=100,
                chunk_overlap=10,
                deleted_at=datetime.now(timezone.utc) - timedelta(days=120),
            )
        )
        s.commit()

    from app.api import admin_routes
    from app.core import security as sec_mod
    from app.rag import service as rag_service

    secured = replace(
        settings,
        auth_enabled=True,
        jwt_secret_key="ret-test-secret-key-32-chars!!!!",
        database_url="sqlite+pysqlite:///:memory:",
    )
    monkeypatch.setattr(sec_mod, "settings", secured)
    monkeypatch.setattr(rag_service, "settings", secured)
    monkeypatch.setattr(admin_routes, "settings", secured)
    monkeypatch.setattr(admin_routes, "get_session_factory", lambda: SessionLocal)

    client = TestClient(create_app())
    admin_tok = create_access_token(user_id="a1", tenant_id=str(tid), role="org_admin")

    an = client.get("/api/v1/admin/analytics", headers={"Authorization": f"Bearer {admin_tok}"})
    assert an.status_code == 200
    assert an.json()["total_documents"] == 0

    purge = client.post("/api/v1/admin/retention/purge?retention_days=90", headers={"Authorization": f"Bearer {admin_tok}"})
    assert purge.status_code == 200
    assert purge.json()["purged"]["soft_deleted_documents"] == 1
    engine.dispose()
