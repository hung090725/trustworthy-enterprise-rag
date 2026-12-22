"""PostgreSQL + pgvector repository for tenant-isolated document persistence and retrieval."""

from collections.abc import Sequence
from datetime import datetime, timezone
import hashlib
from typing import Any
import uuid

from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.security import AuthenticatedUser, can_access_document
from app.db.models import (
    AuditLog,
    ChunkEmbedding,
    Document,
    DocumentAccessGrant,
    DocumentChunk,
    DocumentVersion,
    IngestionJob,
)
from app.db.session import set_tenant_context
from app.db.vector_utils import validate_vector_payload
from app.ingestion.pipeline import IngestionResult
from app.retrieval.hybrid import EvidenceCandidate, build_pgvector_hybrid_sql


def sha256_text(content: str) -> str:
    """Return lowercase SHA-256 hex digest of UTF-8 text."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _to_uuid(value: str | uuid.UUID) -> uuid.UUID:
    return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


def _optional_uuid(value: str | uuid.UUID | None) -> uuid.UUID | None:
    if value is None:
        return None
    if isinstance(value, uuid.UUID):
        return value
    try:
        return uuid.UUID(str(value))
    except ValueError:
        return None


class DocumentRepository:
    """Tenant-scoped repository managing documents, chunks, grants, embeddings, and audit logs."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def _bind_rls_if_postgres(self, tenant_id: uuid.UUID) -> None:
        bind = self.session.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            set_tenant_context(self.session, str(tenant_id))

    def _configure_hnsw_rls_session(self) -> None:
        """Enable pgvector >= 0.8.0 HNSW iterative scan & ef_search so RLS filtering never starves small tenants."""
        bind = self.session.get_bind()
        if bind is None or bind.dialect.name != "postgresql":
            return
        ef = max(40, int(settings.pgvector_hnsw_ef_search))
        max_tuples = max(1000, int(settings.pgvector_hnsw_max_scan_tuples))
        mode = settings.pgvector_hnsw_iterative_scan
        if mode not in {"off", "relaxed_order", "strict_order"}:
            mode = "relaxed_order"
        for stmt_sql in (
            f"SET LOCAL hnsw.ef_search = {ef}",
            f"SET LOCAL hnsw.iterative_scan = {mode}",
            f"SET LOCAL hnsw.max_scan_tuples = {max_tuples}",
        ):
            try:
                with self.session.begin_nested():
                    self.session.execute(text(stmt_sql))
            except Exception:
                # Gracefully ignore on pgvector < 0.8.0 without aborting the outer transaction
                pass

    def save_ingested_document(
        self,
        *,
        tenant_id: str | uuid.UUID,
        result: IngestionResult,
        raw_content_for_hash: str,
        classification: str = "internal",
        department: str | None = None,
        mime_type: str = "text/plain",
        created_by_user_id: str | uuid.UUID | None = None,
        embeddings: Sequence[Sequence[float]] | None = None,
        expected_dimension: int | None = None,
        grants: Sequence[tuple[str, str, str]] = (),
        request_id: str = "system",
    ) -> tuple[Document, bool]:
        """Persist an ingested document and its chunks idempotently.

        Returns (document, created) where created=False if the exact (tenant, source_file, hash) already exists.
        """
        tid = _to_uuid(tenant_id)
        uid = _to_uuid(created_by_user_id) if created_by_user_id else None
        self._bind_rls_if_postgres(tid)

        if embeddings is not None and len(embeddings) != len(result.chunks):
            raise ValueError(
                f"Embeddings count ({len(embeddings)}) must match chunks count ({len(result.chunks)})."
            )

        file_hash = sha256_text(raw_content_for_hash)
        existing = self.session.execute(
            select(Document).where(
                Document.tenant_id == tid,
                Document.source_file == result.source_file,
                Document.file_hash_sha256 == file_hash,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing, False

        status = "indexed" if embeddings is not None else "ingested"
        started_at = datetime.now(timezone.utc)
        doc = Document(
            tenant_id=tid,
            source_file=result.source_file,
            file_hash_sha256=file_hash,
            mime_type=mime_type,
            department=department,
            classification=classification,
            status=status,
            current_version_no=1,
            original_char_count=result.original_char_count,
            cleaned_char_count=result.cleaned_char_count,
            chunk_size=result.chunk_size,
            chunk_overlap=result.chunk_overlap,
            created_by_user_id=uid,
        )
        self.session.add(doc)
        self.session.flush()

        version = DocumentVersion(
            tenant_id=tid,
            document_id=doc.id,
            version_no=1,
            file_hash_sha256=file_hash,
            original_char_count=result.original_char_count,
            cleaned_char_count=result.cleaned_char_count,
            chunk_size=result.chunk_size,
            chunk_overlap=result.chunk_overlap,
            change_summary="Initial ingestion",
            created_by_user_id=uid,
        )
        self.session.add(version)
        self.session.flush()

        active_model = (
            settings.gemini_embedding_model
            if settings.ai_provider == "gemini"
            else settings.ollama_embedding_model
        )

        bind = self.session.get_bind()
        is_pg = bind is not None and bind.dialect.name == "postgresql"
        for idx, chunk in enumerate(result.chunks):
            vec = list(embeddings[idx]) if embeddings is not None else None
            if vec is not None:
                target_dim = expected_dimension if expected_dimension is not None else (
                    settings.embedding_dimension if is_pg else len(vec)
                )
                valid_vec, raw_vec_status = validate_vector_payload(vec, expected_dimension=target_dim)
                vec_status = (
                    "invalid_dimension"
                    if raw_vec_status.startswith("dimension_mismatch")
                    else ("ready" if valid_vec else "failed")
                )
            else:
                valid_vec, vec_status = False, "pending"
            c_hash = sha256_text(chunk.content)
            chunk_row = DocumentChunk(
                tenant_id=tid,
                document_id=doc.id,
                version_id=version.id,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                start_position=chunk.start_position,
                end_position=chunk.end_position,
                content_sha256=c_hash,
                embedding=vec if valid_vec else None,
                metadata_json={
                    "tenant_id": str(tid),
                    "source_file": chunk.source_file,
                    "source_location": f"{chunk.source_file}:{chunk.start_position}-{chunk.end_position}",
                    "document_version_id": str(version.id),
                    "section": getattr(chunk, "section", None),
                    "page_number": getattr(chunk, "page_number", None),
                    "chunk_strategy": getattr(chunk, "strategy", "fixed"),
                    "classification": classification,
                    "department": department,
                    "embedding_model": active_model if vec is not None else None,
                },
            )
            self.session.add(chunk_row)
            self.session.flush()

            if vec is not None:
                self.session.add(
                    ChunkEmbedding(
                        tenant_id=tid,
                        chunk_id=chunk_row.id,
                        model_name=active_model,
                        model_version="v1",
                        dimension=len(vec),
                        metric_type="cosine",
                        vector_status=vec_status,
                        embedding=vec if valid_vec else None,
                        is_active=valid_vec,
                    )
                )

        for subject_type, subject_value, permission in grants:
            self.session.add(
                DocumentAccessGrant(
                    tenant_id=tid,
                    document_id=doc.id,
                    subject_type=subject_type,
                    subject_value=subject_value,
                    permission=permission,
                )
            )

        self.session.add(
            IngestionJob(
                tenant_id=tid,
                document_id=doc.id,
                source_file=doc.source_file,
                status="completed",
                total_chunks=len(result.chunks),
                created_by_user_id=uid,
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
            )
        )

        self.session.add(
            AuditLog(
                tenant_id=tid,
                user_id=uid,
                request_id=request_id,
                action="document.ingest",
                resource_type="document",
                resource_id=str(doc.id),
                outcome="allow",
                details_json={
                    "source_file": doc.source_file,
                    "document_version_id": str(version.id),
                    "classification": classification,
                    "total_chunks": len(result.chunks),
                },
            )
        )
        self.session.flush()
        return doc, True

    def list_authorized_document_ids(self, user: AuthenticatedUser) -> list[uuid.UUID]:
        """Return document IDs within user's tenant that the user is permitted to read."""
        tid = _to_uuid(user.tenant_id)
        self._bind_rls_if_postgres(tid)

        docs = (
            self.session.execute(
                select(Document)
                .where(
                    Document.tenant_id == tid,
                    Document.status != "archived",
                    Document.deleted_at.is_(None),
                )
                .options(selectinload(Document.access_grants))
            )
            .scalars()
            .all()
        )
        allowed: list[uuid.UUID] = []
        for doc in docs:
            grant_tuples = [
                (g.subject_type, g.subject_value, g.permission) for g in doc.access_grants
            ]
            if can_access_document(
                user,
                document_tenant_id=str(doc.tenant_id),
                document_classification=doc.classification,
                document_department=doc.department,
                grants=grant_tuples,
                required_permission="read",
            ):
                allowed.append(doc.id)
        return allowed

    def fetch_authorized_candidates(self, user: AuthenticatedUser) -> list[EvidenceCandidate]:
        """Load authorized DocumentChunk rows as EvidenceCandidate objects for hybrid retrieval."""
        tid = _to_uuid(user.tenant_id)
        allowed_ids = self.list_authorized_document_ids(user)
        if not allowed_ids:
            return []

        rows = (
            self.session.execute(
                select(DocumentChunk, Document)
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(
                    DocumentChunk.tenant_id == tid,
                    DocumentChunk.document_id.in_(allowed_ids),
                )
                .order_by(Document.source_file, DocumentChunk.chunk_index)
            )
            .all()
        )
        candidates: list[EvidenceCandidate] = []
        for chunk, doc in rows:
            emb = tuple(float(x) for x in chunk.embedding) if chunk.embedding is not None else None
            candidates.append(
                EvidenceCandidate(
                    evidence_id=str(chunk.id),
                    tenant_id=str(chunk.tenant_id),
                    document_id=str(chunk.document_id),
                    source_file=doc.source_file,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    start_position=chunk.start_position,
                    end_position=chunk.end_position,
                    classification=doc.classification,
                    department=doc.department,
                    embedding=emb,
                    document_version_id=str(chunk.version_id) if chunk.version_id else None,
                )
            )
        return candidates

    def hybrid_search_pgvector(
        self,
        *,
        user: AuthenticatedUser,
        query_text: str,
        query_embedding: Sequence[float],
        top_k: int = 5,
        candidate_limit: int = 20,
        rrf_k: int = 60,
        classification_filter: str | None = None,
        department_filter: str | None = None,
    ) -> list[dict[str, Any]]:
        """Execute tenant-scoped pgvector + FTS + pg_trgm RRF SQL on PostgreSQL."""
        tid = _to_uuid(user.tenant_id)
        allowed_ids = self.list_authorized_document_ids(user)
        if not allowed_ids:
            return []

        self._bind_rls_if_postgres(tid)
        self._configure_hnsw_rls_session()
        sql = text(
            build_pgvector_hybrid_sql(
                use_halfvec=settings.pgvector_use_halfvec,
                embedding_dim=settings.embedding_dimension,
            )
        )
        vec_literal = "[" + ",".join(str(float(x)) for x in query_embedding) + "]"
        rows = (
            self.session.execute(
                sql,
                {
                    "tenant_id": tid,
                    "allowed_document_ids": allowed_ids,
                    "query_text": query_text,
                    "query_embedding": vec_literal,
                    "candidate_limit": candidate_limit,
                    "rrf_k": rrf_k,
                    "top_k": top_k,
                    "classification_filter": classification_filter,
                    "department_filter": department_filter,
                },
            )
            .mappings()
            .all()
        )
        return [dict(row) for row in rows]

    def delete_document_securely(
        self,
        *,
        user: AuthenticatedUser,
        document_id: str | uuid.UUID,
        request_id: str = "system",
    ) -> bool:
        """Delete a document scoped strictly to user's tenant and record an audit event."""
        tid = _to_uuid(user.tenant_id)
        did = _to_uuid(document_id)
        self._bind_rls_if_postgres(tid)

        doc = self.session.execute(
            select(Document).where(Document.id == did, Document.tenant_id == tid)
        ).scalar_one_or_none()
        if doc is None:
            return False

        source_file = doc.source_file
        self.session.delete(doc)
        self.record_audit_event(
            tenant_id=tid,
            user_id=user.user_id,
            request_id=request_id,
            action="document.delete",
            resource_type="document",
            resource_id=str(did),
            outcome="allow",
            details={"source_file": source_file},
        )
        self.session.flush()
        return True

    def record_audit_event(
        self,
        *,
        tenant_id: str | uuid.UUID | None,
        user_id: str | uuid.UUID | None,
        request_id: str,
        action: str,
        resource_type: str,
        resource_id: str | None,
        outcome: str,
        details: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Append a security/audit event row."""
        entry = AuditLog(
            tenant_id=_to_uuid(tenant_id) if tenant_id else None,
            user_id=_optional_uuid(user_id),
            request_id=request_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            details_json=details or {},
        )
        self.session.add(entry)
        self.session.flush()
        return entry
