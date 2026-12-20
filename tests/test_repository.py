"""ORM integration tests for DocumentRepository (persistence, idempotency, RBAC, tenant isolation)."""

import uuid

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import AuthenticatedUser
from app.db.base import Base
from app.db.models import AuditLog, Document, DocumentChunk, Tenant
from app.db.repository import DocumentRepository
from app.ingestion.pipeline import IngestionPipeline
from app.retrieval.hybrid import retrieve_authorized_hybrid


@pytest.fixture()
def db_session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    session = factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _create_tenant(session: Session, slug: str, name: str) -> Tenant:
    tenant = Tenant(id=uuid.uuid4(), slug=slug, name=name)
    session.add(tenant)
    session.flush()
    return tenant


def test_save_ingested_document_is_idempotent_and_writes_audit_log(db_session: Session) -> None:
    tenant = _create_tenant(db_session, "abc-corp", "ABC Corporation")
    pipeline = IngestionPipeline()
    raw_text = "Chính sách nghỉ phép ABC Corporation: Nhân sự chính thức có 12 ngày phép năm."
    ingested = pipeline.process_raw_text(raw_text, source_file="02_chinh_sach_nghi_phep.txt", chunk_size=200, chunk_overlap=20)

    repo = DocumentRepository(db_session)
    doc1, created1 = repo.save_ingested_document(
        tenant_id=tenant.id,
        result=ingested,
        raw_content_for_hash=raw_text,
        classification="internal",
        embeddings=[[0.1, 0.2, 0.3] for _ in ingested.chunks],
        request_id="req-ingest-01",
    )
    doc2, created2 = repo.save_ingested_document(
        tenant_id=tenant.id,
        result=ingested,
        raw_content_for_hash=raw_text,
        classification="internal",
        request_id="req-ingest-02",
    )

    assert created1 is True
    assert created2 is False
    assert doc1.id == doc2.id
    assert doc1.status == "indexed"

    chunks = db_session.execute(select(DocumentChunk).where(DocumentChunk.document_id == doc1.id)).scalars().all()
    assert len(chunks) == len(ingested.chunks)
    assert chunks[0].embedding == [0.1, 0.2, 0.3]

    logs = db_session.execute(select(AuditLog).where(AuditLog.tenant_id == tenant.id)).scalars().all()
    assert len(logs) == 1
    assert logs[0].action == "document.ingest"
    assert logs[0].request_id == "req-ingest-01"


def test_save_ingested_document_rejects_mismatched_embeddings_count(db_session: Session) -> None:
    tenant = _create_tenant(db_session, "abc-err", "ABC Error")
    ingested = IngestionPipeline().process_raw_text(
        "Đoạn văn bản dài để tạo nhiều chunk. " * 20,
        source_file="long.txt",
        chunk_size=120,
        chunk_overlap=20,
    )
    assert len(ingested.chunks) >= 2

    repo = DocumentRepository(db_session)
    with pytest.raises(ValueError, match="Embeddings count"):
        repo.save_ingested_document(
            tenant_id=tenant.id,
            result=ingested,
            raw_content_for_hash="raw",
            embeddings=[[0.1, 0.2]],
        )


def test_repository_enforces_strict_tenant_isolation_and_rbac_grants(db_session: Session) -> None:
    tenant_a = _create_tenant(db_session, "tenant-a", "Tenant A")
    tenant_b = _create_tenant(db_session, "tenant-b", "Tenant B")
    pipeline = IngestionPipeline()
    repo = DocumentRepository(db_session)

    # Tenant A: 1 internal doc + 1 confidential HR doc
    repo.save_ingested_document(
        tenant_id=tenant_a.id,
        result=pipeline.process_raw_text("Quy trình làm việc nội bộ Tenant A.", source_file="a_internal.txt"),
        raw_content_for_hash="a-internal",
        classification="internal",
    )
    repo.save_ingested_document(
        tenant_id=tenant_a.id,
        result=pipeline.process_raw_text("Tài liệu lương thưởng mật phòng HR Tenant A.", source_file="a_hr_secret.txt"),
        raw_content_for_hash="a-hr",
        classification="confidential",
        department="hr",
        grants=[("department", "hr", "read")],
    )
    # Tenant B: 1 public doc
    repo.save_ingested_document(
        tenant_id=tenant_b.id,
        result=pipeline.process_raw_text("Tài liệu công khai của Tenant B.", source_file="b_public.txt"),
        raw_content_for_hash="b-public",
        classification="public",
    )

    viewer_a_hr = AuthenticatedUser(user_id="u1", tenant_id=str(tenant_a.id), role="viewer", department="hr")
    viewer_a_sales = AuthenticatedUser(user_id="u2", tenant_id=str(tenant_a.id), role="viewer", department="sales")
    admin_b = AuthenticatedUser(user_id="u3", tenant_id=str(tenant_b.id), role="admin")

    hr_files = {c.source_file for c in repo.fetch_authorized_candidates(viewer_a_hr)}
    sales_files = {c.source_file for c in repo.fetch_authorized_candidates(viewer_a_sales)}
    admin_b_files = {c.source_file for c in repo.fetch_authorized_candidates(admin_b)}

    assert hr_files == {"a_internal.txt", "a_hr_secret.txt"}
    assert sales_files == {"a_internal.txt"}
    assert admin_b_files == {"b_public.txt"}

    # End-to-end feed into hybrid retriever
    hits = retrieve_authorized_hybrid(
        user=viewer_a_sales,
        query="lương thưởng mật phòng HR",
        candidates=repo.fetch_authorized_candidates(viewer_a_sales),
        top_k=5,
    )
    assert all(h.candidate.source_file != "a_hr_secret.txt" for h in hits)
