"""Phase 3 Database Engineering tests: migrations (upgrade+downgrade SQL), 23-table schema, soft delete & vector utils."""

import math
import subprocess
import sys
import uuid

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import AuthenticatedUser, hash_password
from app.db import (
    Base,
    ChunkEmbedding,
    Citation,
    Conversation,
    Department,
    Document,
    DocumentChunk,
    DocumentTag,
    DocumentVersion,
    EvaluationCase,
    EvaluationDataset,
    EvaluationResult,
    EvaluationRun,
    Feedback,
    IngestionJob,
    Message,
    Permission,
    Role,
    RolePermission,
    Tenant,
    User,
    UserRole,
)
from app.db.repository import DocumentRepository
from app.db.vector_utils import (
    EmbeddingModelSpec,
    check_reembedding_required,
    validate_vector_payload,
)
from app.ingestion.pipeline import IngestionPipeline


def test_all_enterprise_tables_present_in_metadata() -> None:
    expected = {
        "tenants",
        "departments",
        "users",
        "roles",
        "permissions",
        "user_roles",
        "role_permissions",
        "documents",
        "document_versions",
        "document_chunks",
        "embeddings",
        "document_access_grants",
        "document_tags",
        "ingestion_jobs",
        "conversations",
        "messages",
        "citations",
        "feedback",
        "evaluation_datasets",
        "evaluation_cases",
        "evaluation_runs",
        "evaluation_results",
        "audit_logs",
    }
    assert expected.issubset(set(Base.metadata.tables.keys()))


def test_alembic_upgrade_and_downgrade_sql_render_cleanly() -> None:
    up = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head", "--sql"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert up.returncode == 0
    assert "CREATE EXTENSION IF NOT EXISTS vector" in up.stdout
    assert "CREATE TABLE embeddings" in up.stdout
    assert "ix_embeddings_vector_hnsw" in up.stdout
    assert "ix_document_chunks_content_trgm" in up.stdout

    down = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "head:base", "--sql"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert down.returncode == 0
    assert "DROP TABLE evaluation_results" in down.stdout
    assert "DROP TABLE tenants" in down.stdout


def test_vector_validation_and_reembedding_strategy() -> None:
    assert validate_vector_payload([0.1] * 768, expected_dimension=768) == (True, "ready")
    assert validate_vector_payload(None, expected_dimension=768) == (False, "null_vector")
    ok, reason = validate_vector_payload([0.1, 0.2], expected_dimension=768)
    assert ok is False and "dimension_mismatch" in reason
    assert validate_vector_payload([0.1, math.nan], expected_dimension=2) == (False, "non_finite_component")

    same = EmbeddingModelSpec("gemini-embedding-001", "v1", 768, "cosine")
    diff_dim = EmbeddingModelSpec("new-embed", "v2", 1024, "cosine")
    assert check_reembedding_required(current_model="gemini-embedding-001", current_dimension=768, target=same) is False
    assert check_reembedding_required(current_model="gemini-embedding-001", current_dimension=768, target=diff_dim) is True


def test_orm_roundtrip_for_rbac_versioning_embeddings_rag_and_eval() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with SessionLocal() as session:
        tenant = Tenant(id=uuid.uuid4(), slug="abc-corp", name="ABC Corporation")
        dept = Department(id=uuid.uuid4(), tenant_id=tenant.id, code="hr", name="Human Resources")
        role = Role(id=uuid.uuid4(), tenant_id=tenant.id, name="hr_editor")
        perm = Permission(id=uuid.uuid4(), code="document:read")
        user = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            department_id=dept.id,
            email="hr@abc-corp.example.com",
            full_name="Demo HR",
            role="editor",
            department="hr",
            hashed_password=hash_password("StrongPass#2026"),
        )
        session.add_all([tenant, dept, role, perm, user])
        session.flush()

        session.add_all([
            UserRole(tenant_id=tenant.id, user_id=user.id, role_id=role.id),
            RolePermission(tenant_id=tenant.id, role_id=role.id, permission_id=perm.id),
        ])

        doc = Document(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            department_id=dept.id,
            source_file="hr_policy.txt",
            file_hash_sha256="a" * 64,
            original_char_count=50,
            cleaned_char_count=48,
            chunk_size=200,
            chunk_overlap=20,
            created_by_user_id=user.id,
        )
        session.add(doc)
        session.flush()

        ver = DocumentVersion(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            document_id=doc.id,
            version_no=1,
            file_hash_sha256="a" * 64,
            original_char_count=50,
            cleaned_char_count=48,
            chunk_size=200,
            chunk_overlap=20,
            created_by_user_id=user.id,
        )
        session.add(ver)
        session.flush()

        chunk = DocumentChunk(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            document_id=doc.id,
            version_id=ver.id,
            chunk_index=0,
            content="Nhân sự được nghỉ 12 ngày phép.",
            start_position=0,
            end_position=31,
            content_sha256="b" * 64,
        )
        session.add(chunk)
        session.flush()

        emb = ChunkEmbedding(
            tenant_id=tenant.id,
            chunk_id=chunk.id,
            model_name="gemini-embedding-001",
            model_version="v1",
            dimension=768,
            metric_type="cosine",
            vector_status="ready",
            embedding=[0.01] * 768,
            is_active=True,
        )
        tag = DocumentTag(tenant_id=tenant.id, document_id=doc.id, tag_key="topic", tag_value="hr")
        job = IngestionJob(tenant_id=tenant.id, document_id=doc.id, source_file="hr_policy.txt", status="completed", total_chunks=1)
        conv = Conversation(id=uuid.uuid4(), tenant_id=tenant.id, user_id=user.id, title="Hỏi phép năm")
        session.add_all([emb, tag, job, conv])
        session.flush()

        msg = Message(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            conversation_id=conv.id,
            role="assistant",
            content="12 ngày phép.",
            status="verified",
            verification_ratio=1.0,
        )
        session.add(msg)
        session.flush()

        cit = Citation(
            tenant_id=tenant.id,
            message_id=msg.id,
            chunk_id=chunk.id,
            document_id=doc.id,
            source_file="hr_policy.txt",
            chunk_index=0,
            quoted_text="12 ngày phép",
            start_position=18,
            end_position=30,
            verified=True,
            verification_reason="verified_exact_substring",
        )
        fb = Feedback(tenant_id=tenant.id, message_id=msg.id, user_id=user.id, rating=1, comment="Chính xác")
        ds = EvaluationDataset(id=uuid.uuid4(), tenant_id=tenant.id, name="abc_golden", version="1.0")
        session.add_all([cit, fb, ds])
        session.flush()

        case = EvaluationCase(id=uuid.uuid4(), tenant_id=tenant.id, dataset_id=ds.id, case_key="c1", question="Phép năm?")
        run = EvaluationRun(id=uuid.uuid4(), tenant_id=tenant.id, dataset_id=ds.id, embedding_model="gemini-embedding-001", llm_model="gemini-3.5-flash-lite", top_k=3, recall_at_k=1.0)
        session.add_all([case, run])
        session.flush()

        res = EvaluationResult(tenant_id=tenant.id, run_id=run.id, case_id=case.id, abstained=False, recall_at_k=1.0, reciprocal_rank=1.0, quote_hit=True)
        session.add(res)
        session.commit()

        # Soft-delete test: deleted_at excludes document from repository retrieval
        from datetime import datetime, timezone
        doc.deleted_at = datetime.now(timezone.utc)
        session.commit()
        repo = DocumentRepository(session)
        viewer = AuthenticatedUser(user_id=str(user.id), tenant_id=str(tenant.id), role="admin")
        assert repo.list_authorized_document_ids(viewer) == []

    engine.dispose()


def test_partial_transaction_rollback_preserves_consistency() -> None:
    """Verify failed transaction rolls back without leaving orphan document rows."""
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with SessionLocal() as session:
        tenant = Tenant(id=uuid.uuid4(), slug="rollback-corp", name="Rollback Corp")
        session.add(tenant)
        session.commit()

    with SessionLocal() as session:
        doc = Document(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            source_file="broken.txt",
            file_hash_sha256="c" * 64,
            original_char_count=10,
            cleaned_char_count=10,
            chunk_size=100,
            chunk_overlap=10,
        )
        session.add(doc)
        session.flush()
        session.rollback()

    with SessionLocal() as session:
        assert session.query(Document).count() == 0

    engine.dispose()


def test_remaining_endpoints_enforce_auth_when_auth_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify eval/summary, eval/history, and verify-claims reject anonymous calls when AUTH_ENABLED=true."""
    from dataclasses import replace

    from fastapi.testclient import TestClient

    from app.core.config import settings
    from main import create_app

    secured = replace(settings, auth_enabled=True, jwt_secret_key="test-secret-key-for-phase1-regression")
    monkeypatch.setattr("app.core.security.settings", secured)
    monkeypatch.setattr("app.rag.service.settings", secured)
    client = TestClient(create_app())

    assert client.get("/api/v1/rag/eval/summary").status_code == 401
    assert client.get("/api/v1/rag/eval/history").status_code == 401
    assert client.post(
        "/api/v1/rag/verify-claims",
        json={"question": "test", "evidence": [], "claims": []},
    ).status_code == 401
