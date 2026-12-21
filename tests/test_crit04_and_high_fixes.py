"""Regression tests for CRIT-04 and HIGH-01, HIGH-04, HIGH-05, HIGH-06 fixes."""

from dataclasses import replace
from datetime import datetime, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings
from app.core.security import AuthenticatedUser, create_access_token, create_refresh_token, hash_password
from app.db.models import Base, ChunkEmbedding, Document, Tenant, User
from app.db.repository import DocumentRepository
from app.ingestion.pipeline import IngestionPipeline
from app.rag.evidence_first import ClaimDraft, CitationVerification, detect_evidence_contradictions, verify_claims_against_evidence
from app.retrieval.hybrid import EvidenceCandidate, build_pgvector_hybrid_sql
from main import create_app


def test_crit04_soft_deleted_doc_hidden_jobs_and_metrics_require_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tid = uuid.uuid4()
    did = uuid.uuid4()
    with SessionLocal() as session:
        session.add(Tenant(id=tid, slug="crit04-corp", name="CRIT04 Corp"))
        session.add(
            Document(
                id=did,
                tenant_id=tid,
                source_file="deleted.txt",
                file_hash_sha256="f" * 64,
                classification="internal",
                status="indexed",
                original_char_count=10,
                cleaned_char_count=10,
                chunk_size=100,
                chunk_overlap=10,
                deleted_at=datetime.now(timezone.utc),
            )
        )
        session.commit()

    from app.api import admin_routes
    from app.core import security as sec_mod
    from app.rag import service as rag_service

    secured = replace(settings, auth_enabled=True, jwt_secret_key="crit04-test-secret-key-32-chars!!", database_url="sqlite+pysqlite:///:memory:")
    monkeypatch.setattr(sec_mod, "settings", secured)
    monkeypatch.setattr(rag_service, "settings", secured)
    monkeypatch.setattr(admin_routes, "settings", secured)
    monkeypatch.setattr(admin_routes, "get_session_factory", lambda: SessionLocal)

    client = TestClient(create_app())
    assert client.get("/metrics").status_code == 401

    viewer_tok = create_access_token(user_id="u1", tenant_id=str(tid), role="viewer")
    admin_tok = create_access_token(user_id="a1", tenant_id=str(tid), role="org_admin")

    assert client.get("/api/v1/admin/jobs", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403
    assert client.get("/api/v1/admin/jobs", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200
    assert client.get(f"/api/v1/admin/documents/{did}", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 404
    engine.dispose()


def test_high01_pgvector_sql_uses_coalesce_gin_expression_and_deleted_at_filter() -> None:
    sql = build_pgvector_hybrid_sql()
    assert "to_tsvector('simple', coalesce(dc.content, ''))" in sql
    assert "d.deleted_at IS NULL" in sql


def test_high04_repository_validates_against_configured_embedding_dimension() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tid = uuid.uuid4()
    with SessionLocal() as session:
        session.add(Tenant(id=tid, slug="vec-corp", name="Vec Corp"))
        session.commit()

        result = IngestionPipeline().process_raw_text("Tài liệu kiểm tra vector 768d.", source_file="vec.txt")
        repo = DocumentRepository(session)
        # Wrong dimension (384 != 768) must NOT be marked ready and must obey CHECK constraint
        doc, created = repo.save_ingested_document(
            tenant_id=tid,
            result=result,
            raw_content_for_hash="Tài liệu kiểm tra vector 768d.",
            embeddings=[[0.1] * 384],
            expected_dimension=768,
        )
        assert created is True
        assert doc.chunks[0].embedding is None
        emb_row = session.query(ChunkEmbedding).filter_by(chunk_id=doc.chunks[0].id).one()
        assert emb_row.vector_status == "invalid_dimension"
    engine.dispose()


def test_high05_refresh_blocks_deactivated_user(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    tid = uuid.uuid4()
    uid = uuid.uuid4()
    with SessionLocal() as session:
        session.add(Tenant(id=tid, slug="ref-corp", name="Ref Corp"))
        session.add(
            User(
                id=uid,
                tenant_id=tid,
                email="inactive@ref-corp.example.com",
                full_name="Inactive User",
                role="viewer",
                hashed_password=hash_password("StrongPass#2026"),
                is_active=False,
            )
        )
        session.commit()

    from app.api import auth_routes
    from app.core import security as sec_mod

    secured = replace(settings, auth_enabled=True, jwt_secret_key="high05-test-secret-key-32-chars!!", database_url="sqlite+pysqlite:///:memory:")
    monkeypatch.setattr(sec_mod, "settings", secured)
    monkeypatch.setattr(auth_routes, "settings", secured)
    monkeypatch.setattr(auth_routes, "get_session_factory", lambda: SessionLocal)

    refresh_tok = create_refresh_token(user_id=str(uid), tenant_id=str(tid), role="viewer")
    client = TestClient(create_app())
    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_tok})
    assert resp.status_code == 401
    engine.dispose()


def test_high06_rejects_short_quote_fabricated_number_and_single_doc_false_contradiction() -> None:
    cand = EvidenceCandidate(
        evidence_id="e1",
        tenant_id="t1",
        document_id="d1",
        source_file="policy.txt",
        chunk_index=0,
        content="Nhân viên chính thức được nghỉ 12 ngày phép năm.",
        start_position=0,
        end_position=48,
    )
    verified, rejected = verify_claims_against_evidence(
        [
            ClaimDraft(statement="Được nghỉ phép.", evidence_id="e1", quote="."),
            ClaimDraft(statement="Nhân viên được nghỉ 99 ngày phép.", evidence_id="e1", quote="nghỉ 12 ngày phép"),
        ],
        [cand],
    )
    assert verified == []
    assert [r.reason for r in rejected] == ["quote_too_short_or_non_substantive", "unsupported_numeric_claim"]

    # Same source mentioning both terms should not trigger cross-source contradiction
    c1 = CitationVerification(statement="Hành vi A được phép.", evidence_id="e1", quote="được phép", verified=True, reason="ok", source_file="same.txt")
    c2 = CitationVerification(statement="Hành vi B không được phép.", evidence_id="e2", quote="không được phép", verified=True, reason="ok", source_file="same.txt")
    has_conflict, _ = detect_evidence_contradictions([c1, c2])
    assert has_conflict is False


def test_med02_med03_rate_limit_coverage_and_updated_app_metadata() -> None:
    from main import _RATE_LIMITED_PATHS

    for path in (
        "/api/v1/rag/ask",
        "/api/v1/ingestion/upload",
        "/api/v1/ingestion/file",
        "/api/v1/ingestion/text",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/password-reset/request",
        "/api/v1/auth/password-reset/confirm",
    ):
        assert path in _RATE_LIMITED_PATHS

    app = create_app()
    assert "Week 1 Module" not in app.description


def test_p1_db_revocation_vector_regression_and_entailment_overlap(monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy import text
    from app.core import security as sec_mod
    from app.db import session as db_session
    from app.evaluation.regression import run_regression_suite

    # 1. Persistent DB TokenRevocationStore survives in-memory clear()
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionLocal() as session:
        session.execute(
            text("CREATE TABLE revoked_tokens (jti VARCHAR(64) PRIMARY KEY, expires_at INTEGER NOT NULL)")
        )
        session.commit()

    monkeypatch.setattr(sec_mod, "settings", replace(settings, database_url="sqlite+pysqlite:///:memory:"))
    monkeypatch.setattr(db_session, "get_session_factory", lambda: SessionLocal)

    store = sec_mod.TokenRevocationStore()
    store.revoke("jti-persist-1")
    store.clear()  # Simulate process restart
    assert store.is_revoked("jti-persist-1") is True
    engine.dispose()

    # 2. Regression suite accepts an EmbeddingProvider for Hybrid Vector + Lexical evaluation
    class _StubEmbedder:
        def embed(self, texts):
            vecs = []
            for t in texts:
                v = [0.0] * 32
                for tok in t.lower().split():
                    v[sum(ord(c) for c in tok) % 32] += 1.0
                vecs.append(v)
            return vecs

    summary = run_regression_suite(embedder=_StubEmbedder())
    assert summary.total_cases == 10
    assert summary.mean_recall_at_k >= 0.70

    # 3. Unrelated statement piggybacking on a valid quote is rejected
    cand = EvidenceCandidate(
        evidence_id="e1",
        tenant_id="t1",
        document_id="d1",
        source_file="policy.txt",
        chunk_index=0,
        content="Nhân viên chính thức được nghỉ 12 ngày phép năm.",
        start_position=0,
        end_position=48,
    )
    verified, rejected = verify_claims_against_evidence(
        [ClaimDraft(statement="XYZABC hoàn toàn không liên quan.", evidence_id="e1", quote="nghỉ 12 ngày phép")],
        [cand],
    )
    assert verified == []
    assert rejected[0].reason == "statement_unrelated_to_source_chunk"
