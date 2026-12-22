"""API route handlers for the Document Ingestion & Chunking module."""

from pathlib import Path
import uuid

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy import select

from app.ai.factory import create_embedding_provider
from app.ai.ollama_client import AIProviderError

from app.api.schemas import (
    ChunkMetadataSchema,
    DocumentListResponse,
    ErrorResponse,
    IngestFileRequest,
    IngestResponse,
    IngestTextRequest,
)
from app.core.config import settings
from app.core.exceptions import (
    AccessDeniedPathError,
    AuthorizationError,
    DocumentNotFoundError,
    DocumentReadError,
    EmptyDocumentError,
    LLMUnavailableError,
    PayloadTooLargeError,
    UnsupportedFormatError,
)
from app.core.security import AuthenticatedUser, require_roles
from app.db.models import Tenant
from app.db.repository import DocumentRepository, _optional_uuid
from app.db.session import get_session_factory
from app.ingestion.chunker import validate_chunk_config
from app.ingestion.loader import extract_text_from_bytes
from app.ingestion.pipeline import IngestionPipeline, IngestionResult
from app.ingestion.security_scan import sanitize_filename
from app.ingestion.state_machine import IngestionJobManager
from app.rag.service import resolve_request_user

router = APIRouter(prefix="/api/v1/ingestion", tags=["Document Ingestion"])
_UPLOAD_READ_CHUNK_BYTES = 64 * 1024  # 64 KB streaming buffer to avoid unbounded RAM spikes
ingestion_job_manager = IngestionJobManager(max_workers=2)
_WRITE_ROLES = frozenset({"super_admin", "org_admin", "admin", "department_manager", "employee", "editor"})
_TENANT_ADMIN_ROLES = frozenset({"super_admin", "org_admin", "admin"})


def _enforce_ingestion_write_policy(
    user: AuthenticatedUser,
    *,
    classification: str = "internal",
    department: str | None = None,
) -> None:
    """Enforce RBAC for ingestion/upload when AUTH_ENABLED=true."""
    if not settings.auth_enabled:
        return
    if user.role not in _WRITE_ROLES:
        raise AuthorizationError("Your role does not have permission to ingest or upload documents.")
    if classification in {"confidential", "restricted"} and user.role not in _TENANT_ADMIN_ROLES:
        if not user.department or (department is not None and department != user.department):
            raise AuthorizationError(
                "You can only upload confidential/restricted documents for your own department."
            )


def _to_ingest_response(
    result: IngestionResult,
    *,
    persisted_to_db: bool = False,
    document_id: str | None = None,
    classification: str | None = None,
) -> IngestResponse:
    """Map internal IngestionResult dataclass to API IngestResponse schema."""
    return IngestResponse(
        source_file=result.source_file,
        original_char_count=result.original_char_count,
        cleaned_char_count=result.cleaned_char_count,
        total_chunks=result.total_chunks,
        chunk_size=result.chunk_size,
        chunk_overlap=result.chunk_overlap,
        chunks=[
            ChunkMetadataSchema(
                source_file=chunk.source_file,
                chunk_index=chunk.chunk_index,
                content=chunk.content,
                start_position=chunk.start_position,
                end_position=chunk.end_position,
            )
            for chunk in result.chunks
        ],
        persisted_to_db=persisted_to_db,
        document_id=document_id,
        classification=classification,
    )


def _resolve_safe_document_path(raw_file_path: str, allowed_dir: Path) -> Path:
    """Resolve requested path strictly inside allowed_dir to prevent path traversal attacks."""
    if "\x00" in raw_file_path or not raw_file_path.strip():
        raise AccessDeniedPathError("Invalid document path.")

    base_dir = allowed_dir.resolve()
    requested = Path(raw_file_path)
    candidate = requested.resolve() if requested.is_absolute() else (base_dir / requested).resolve()

    if candidate == base_dir or not candidate.is_relative_to(base_dir):
        raise AccessDeniedPathError(
            "Requested file path is outside the allowed document directory."
        )
    return candidate


async def _read_upload_with_limit(file: UploadFile, max_bytes: int, filename: str) -> bytes:
    """Stream UploadFile in fixed-size chunks, abort early on overflow, and always close temp FD."""
    buffer = bytearray()
    total_read = 0
    try:
        while True:
            chunk = await file.read(_UPLOAD_READ_CHUNK_BYTES)
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > max_bytes:
                raise PayloadTooLargeError(
                    f"Uploaded file '{filename}' exceeds maximum allowed size ({max_bytes} bytes)."
                )
            buffer.extend(chunk)
        return bytes(buffer)
    finally:
        await file.close()


@router.get(
    "/documents",
    response_model=DocumentListResponse,
    summary="List available documents",
)
def list_available_documents(
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> DocumentListResponse:
    """List supported documents available inside the configured data directory."""
    data_dir = settings.data_dir
    if not data_dir.exists() or not data_dir.is_dir():
        return DocumentListResponse(data_dir=data_dir.name, documents=[])

    files = sorted(
        item.name
        for item in data_dir.iterdir()
        if item.is_file() and item.suffix.lower() in settings.allowed_extensions
    )
    return DocumentListResponse(data_dir=data_dir.name, documents=files)


@router.post(
    "/file",
    response_model=IngestResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Ingest and chunk a document file from the data directory",
)
def ingest_document_file(
    payload: IngestFileRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> IngestResponse:
    """Load, clean, and chunk a document file stored within the configured data directory."""
    _enforce_ingestion_write_policy(user)
    safe_path = _resolve_safe_document_path(payload.file_path, settings.data_dir)
    pipeline = IngestionPipeline()
    result = pipeline.process_file(
        file_path=safe_path,
        chunk_size=payload.chunk_size,
        chunk_overlap=payload.chunk_overlap,
        allowed_dir=settings.data_dir,
    )
    return _to_ingest_response(result)


@router.delete(
    "/documents/{document_id}",
    summary="Securely delete a tenant-owned document (admin/org_admin/super_admin only)",
)
def delete_document_endpoint(
    document_id: str,
    user: AuthenticatedUser = Depends(require_roles({"super_admin", "org_admin", "admin"})),
) -> dict[str, str]:
    """Delete a document strictly inside caller tenant and log the action."""
    if not settings.database_url:
        raise DocumentReadError("DATABASE_URL is not configured.")
    try:
        parsed_id = uuid.UUID(document_id)
    except ValueError as exc:
        raise DocumentReadError("Invalid document_id UUID.") from exc

    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        repo = DocumentRepository(session)
        deleted = repo.delete_document_securely(
            user=user,
            document_id=parsed_id,
            request_id="api-delete",
        )
        if not deleted:
            raise DocumentNotFoundError("Document not found in your organization.")
        session.commit()
    from app.rag.cache import rag_answer_cache

    rag_answer_cache.invalidate_all()
    rag_answer_cache.bump_tenant_version(user.tenant_id)
    return {"status": "deleted", "document_id": str(parsed_id)}


@router.post(
    "/upload",
    response_model=IngestResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Upload and ingest a TXT, PDF, DOCX, XLSX, MD, HTML, or CSV document",
)
async def upload_and_ingest_document(
    file: UploadFile = File(..., description="Document file to ingest"),
    chunk_size: int | None = Form(default=None, description="Optional chunk size (> 0)"),
    chunk_overlap: int | None = Form(default=None, description="Optional chunk overlap (>= 0)"),
    enable_office_formats: bool = Form(
        default=False,
        description="Allow .pdf, .docx, .xlsx, .md, .html, .htm, and .csv uploads",
    ),
    chunk_strategy: str = Form(
        default="fixed",
        description="Chunking strategy: fixed | recursive | structure_aware",
    ),
    persist_to_db: bool = Form(default=False, description="Persist chunks + 768d embeddings to PostgreSQL"),
    tenant_slug: str = Form(default="abc-corp", description="Demo tenant slug (ignored when AUTH_ENABLED=true)"),
    classification: str = Form(default="internal", description="public | internal | confidential | restricted"),
    department: str | None = Form(default=None, description="Optional owning department for RBAC grants"),
    background: bool = Form(default=False, description="Run chunking, embedding, and persistence in background worker"),
    enable_ocr: bool = Form(default=False, description="Enable Gemini Vision OCR fallback for scanned PDFs"),
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> IngestResponse:
    """Upload a document via multipart/form-data, verify RBAC/tenant, extract & clean text, chunk, and optionally store in PostgreSQL."""
    clean_classification = classification.strip().lower()
    valid_classifications = {"public", "internal", "confidential", "restricted"}
    if clean_classification not in valid_classifications:
        raise DocumentReadError(
            f"Invalid classification '{classification}'. Must be one of: {', '.join(sorted(valid_classifications))}."
        )
    clean_dept = department.strip().lower() if department and department.strip() else None
    _enforce_ingestion_write_policy(
        user,
        classification=clean_classification,
        department=clean_dept,
    )

    resolved_size = chunk_size if chunk_size is not None else settings.default_chunk_size
    resolved_overlap = chunk_overlap if chunk_overlap is not None else settings.default_chunk_overlap
    validate_chunk_config(resolved_size, resolved_overlap)

    filename = sanitize_filename(file.filename)

    allowed_exts = (
        tuple(
            dict.fromkeys(
                (
                    *settings.allowed_extensions,
                    ".md",
                    ".html",
                    ".htm",
                    ".csv",
                    ".pdf",
                    ".docx",
                    ".xlsx",
                    ".jpg",
                    ".jpeg",
                    ".png",
                    ".webp",
                )
            )
        )
        if (enable_office_formats or enable_ocr)
        else settings.allowed_extensions
    )
    extension = Path(filename).suffix.lower()
    if extension not in allowed_exts:
        raise UnsupportedFormatError(
            f"Unsupported file format '{extension or 'none'}'. Supported formats: {', '.join(allowed_exts)}"
        )

    raw_bytes = await _read_upload_with_limit(file, settings.max_file_size_bytes, filename)
    if len(raw_bytes) == 0:
        raise EmptyDocumentError(f"Uploaded file '{filename}' is empty (0 bytes).")

    if background:
        import hashlib as _hashlib

        idem_key = _hashlib.sha256(raw_bytes).hexdigest()
        job, _created = ingestion_job_manager.enqueue(
            tenant_id=user.tenant_id,
            source_file=filename,
            idempotency_key=idem_key,
        )

        def _bg_worker(_job_rec):
            txt = extract_text_from_bytes(raw_bytes, extension, filename, enable_ocr=enable_ocr)
            res = IngestionPipeline().process_raw_text(
                raw_text=txt,
                source_file=filename,
                chunk_size=resolved_size,
                chunk_overlap=resolved_overlap,
                chunk_strategy=chunk_strategy,
            )
            created_doc_id: str | None = None
            if persist_to_db and settings.database_url:
                vecs = create_embedding_provider().embed([c.content for c in res.chunks])
                SessionLocal = get_session_factory()
                with SessionLocal() as session:
                    slug = tenant_slug.strip().lower() or "abc-corp"
                    t_row = session.execute(select(Tenant).where(Tenant.slug == slug)).scalar_one_or_none()
                    if t_row is not None:
                        d_obj, _ = DocumentRepository(session).save_ingested_document(
                            tenant_id=t_row.id,
                            result=res,
                            raw_content_for_hash=txt,
                            classification=clean_classification,
                            department=clean_dept,
                            created_by_user_id=_optional_uuid(user.user_id),
                            embeddings=vecs,
                            request_id="bg-upload",
                        )
                        session.commit()
                        created_doc_id = str(d_obj.id)
            return created_doc_id, res.total_chunks

        if settings.ingestion_queue_backend in {"redis", "celery"}:
            from app.ingestion.object_storage import get_object_storage

            object_key = f"uploads/{user.tenant_id}/{job.job_id}_{filename}"
            get_object_storage().put_bytes(
                object_key,
                raw_bytes,
                content_type=file.content_type or "application/octet-stream",
            )
            task_payload = {
                "job_id": job.job_id,
                "object_key": object_key,
                "source_file": filename,
                "extension": extension,
                "tenant_id": user.tenant_id,
                "tenant_slug": tenant_slug,
                "user_id": user.user_id,
                "classification": clean_classification,
                "department": clean_dept,
                "chunk_size": resolved_size,
                "chunk_overlap": resolved_overlap,
                "chunk_strategy": chunk_strategy,
                "persist_to_db": persist_to_db,
                "enable_ocr": enable_ocr,
            }
            if settings.ingestion_queue_backend == "celery":
                from app.tasks.celery_app import CELERY_AVAILABLE
                from app.tasks.ingestion import ingest_document_task

                if CELERY_AVAILABLE:
                    ingest_document_task.delay(task_payload)
                else:
                    ingestion_job_manager.enqueue_distributed_task(task_payload)
            else:
                ingestion_job_manager.enqueue_distributed_task(task_payload)
        else:
            ingestion_job_manager.submit_background(job.job_id, _bg_worker)
        return IngestResponse(
            source_file=filename,
            original_char_count=len(raw_bytes),
            cleaned_char_count=0,
            total_chunks=0,
            chunk_size=resolved_size,
            chunk_overlap=resolved_overlap,
            chunks=[],
            persisted_to_db=False,
            document_id=None,
            classification=clean_classification,
            job_id=job.job_id,
            job_status=job.state.value,
        )

    decoded_text = extract_text_from_bytes(raw_bytes, extension, filename, enable_ocr=enable_ocr)

    pipeline = IngestionPipeline()
    result = pipeline.process_raw_text(
        raw_text=decoded_text,
        source_file=filename,
        chunk_size=resolved_size,
        chunk_overlap=resolved_overlap,
        chunk_strategy=chunk_strategy,
    )

    persisted = False
    doc_id: str | None = None
    if persist_to_db:
        if not settings.database_url:
            raise DocumentReadError("DATABASE_URL is not configured; cannot persist document to PostgreSQL.")
        try:
            vectors = create_embedding_provider().embed([c.content for c in result.chunks])
        except AIProviderError as exc:
            raise LLMUnavailableError("Embedding provider unavailable while indexing uploaded document.") from exc

        grants = (
            [("department", clean_dept, "read")]
            if clean_dept and clean_classification in {"confidential", "restricted"}
            else []
        )
        mime_map = {
            ".txt": "text/plain",
            ".md": "text/markdown",
            ".html": "text/html",
            ".htm": "text/html",
            ".csv": "text/csv",
            ".pdf": "application/pdf",
            ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        }
        SessionLocal = get_session_factory()
        with SessionLocal() as session:
            # Resolve tenant strictly from verified JWT when AUTH_ENABLED=true; never auto-create tenants here.
            if settings.auth_enabled:
                user_tid = _optional_uuid(user.tenant_id)
                tenant = (
                    session.execute(select(Tenant).where(Tenant.id == user_tid)).scalar_one_or_none()
                    if user_tid is not None
                    else session.execute(select(Tenant).where(Tenant.slug == user.tenant_id)).scalar_one_or_none()
                )
                if tenant is None:
                    raise AuthorizationError("Authenticated tenant does not exist or is inactive.")
                requested_slug = tenant_slug.strip().lower()
                if requested_slug and requested_slug not in {tenant.slug, "abc-corp"}:
                    raise AuthorizationError("Cross-tenant document upload is forbidden.")
            else:
                slug = tenant_slug.strip().lower() or "abc-corp"
                tenant = session.execute(select(Tenant).where(Tenant.slug == slug)).scalar_one_or_none()
                if tenant is None:
                    if slug == "abc-corp":
                        tenant = Tenant(id=uuid.uuid4(), slug="abc-corp", name="ABC Corporation (Demo)")
                        session.add(tenant)
                        session.flush()
                    else:
                        raise DocumentNotFoundError(
                            f"Tenant '{slug}' does not exist. Create tenants via administrative provisioning."
                        )

            repo = DocumentRepository(session)
            doc, _created = repo.save_ingested_document(
                tenant_id=tenant.id,
                result=result,
                raw_content_for_hash=decoded_text,
                classification=clean_classification,
                department=clean_dept,
                mime_type=mime_map.get(extension, "application/octet-stream"),
                created_by_user_id=_optional_uuid(user.user_id),
                embeddings=vectors,
                grants=grants,
                request_id="web-upload",
            )
            session.commit()
            persisted = True
            doc_id = str(doc.id)
            from app.rag.cache import rag_answer_cache

            rag_answer_cache.invalidate_all()

    return _to_ingest_response(
        result,
        persisted_to_db=persisted,
        document_id=doc_id,
        classification=clean_classification if persisted else None,
    )


@router.get("/jobs/{job_id}", summary="Check background ingestion job progress")
def get_background_job_status(
    job_id: str,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    """Return tenant-isolated status of a background ingestion job."""
    job = ingestion_job_manager.get(job_id)
    if job is None or job.tenant_id != user.tenant_id:
        raise DocumentNotFoundError("Ingestion job not found.")
    return {
        "job_id": job.job_id,
        "source_file": job.source_file,
        "state": job.state.value,
        "attempt": job.attempt,
        "total_chunks": job.total_chunks,
        "processed_chunks": job.processed_chunks,
        "document_id": job.document_id,
        "last_error": job.last_error,
    }


@router.post(
    "/text",
    response_model=IngestResponse,
    responses={
        400: {"model": ErrorResponse},
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Clean and chunk raw text directly",
)
def ingest_raw_text(
    payload: IngestTextRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> IngestResponse:
    """Clean and chunk an inline text payload without reading from disk."""
    _enforce_ingestion_write_policy(user)
    content_size = len(payload.content.encode("utf-8"))
    if content_size > settings.max_file_size_bytes:
        raise PayloadTooLargeError(
            f"Inline text payload exceeds maximum allowed size ({settings.max_file_size_bytes} bytes)."
        )
    safe_source = payload.source_file
    pipeline = IngestionPipeline()
    result = pipeline.process_raw_text(
        raw_text=payload.content,
        source_file=safe_source,
        chunk_size=payload.chunk_size,
        chunk_overlap=payload.chunk_overlap,
    )
    return _to_ingest_response(result)
