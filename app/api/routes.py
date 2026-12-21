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
    DocumentNotFoundError,
    DocumentReadError,
    EmptyDocumentError,
    LLMUnavailableError,
    PayloadTooLargeError,
    UnsupportedFormatError,
)
from app.core.security import AuthenticatedUser, require_roles
from app.db.models import Tenant
from app.db.repository import DocumentRepository
from app.db.session import get_session_factory
from app.ingestion.chunker import validate_chunk_config
from app.ingestion.loader import extract_text_from_bytes
from app.ingestion.pipeline import IngestionPipeline, IngestionResult
from app.ingestion.security_scan import sanitize_filename

router = APIRouter(prefix="/api/v1/ingestion", tags=["Document Ingestion"])
_UPLOAD_READ_CHUNK_BYTES = 64 * 1024  # 64 KB streaming buffer to avoid unbounded RAM spikes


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
    """Stream UploadFile in fixed-size chunks and abort early when exceeding max_bytes."""
    buffer = bytearray()
    total_read = 0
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


@router.get(
    "/documents",
    response_model=DocumentListResponse,
    summary="List available documents",
)
def list_available_documents() -> DocumentListResponse:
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
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Ingest and chunk a document file from the data directory",
)
def ingest_document_file(payload: IngestFileRequest) -> IngestResponse:
    """Load, clean, and chunk a document file stored within the configured data directory."""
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
    return {"status": "deleted", "document_id": str(parsed_id)}


@router.post(
    "/upload",
    response_model=IngestResponse,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Upload and ingest a TXT, PDF, or DOCX document",
)
async def upload_and_ingest_document(
    file: UploadFile = File(..., description="UTF-8 .txt file (or .pdf/.docx when enable_office_formats=true)"),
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
    tenant_slug: str = Form(default="abc-corp", description="Target tenant slug when persist_to_db=true"),
    classification: str = Form(default="internal", description="public | internal | confidential | restricted"),
    department: str | None = Form(default=None, description="Optional owning department for RBAC grants"),
) -> IngestResponse:
    """Upload a document via multipart/form-data, extract & clean text, chunk, and optionally store in PostgreSQL."""
    resolved_size = chunk_size if chunk_size is not None else settings.default_chunk_size
    resolved_overlap = chunk_overlap if chunk_overlap is not None else settings.default_chunk_overlap
    validate_chunk_config(resolved_size, resolved_overlap)

    valid_classifications = {"public", "internal", "confidential", "restricted"}
    clean_classification = classification.strip().lower()
    if clean_classification not in valid_classifications:
        raise DocumentReadError(
            f"Invalid classification '{classification}'. Must be one of: {', '.join(sorted(valid_classifications))}."
        )

    filename = sanitize_filename(file.filename)

    allowed_exts = (
        tuple(dict.fromkeys((*settings.allowed_extensions, ".md", ".html", ".htm", ".csv", ".pdf", ".docx", ".xlsx")))
        if enable_office_formats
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

    decoded_text = extract_text_from_bytes(raw_bytes, extension, filename)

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

        clean_dept = department.strip().lower() if department and department.strip() else None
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
            slug = tenant_slug.strip().lower() or "abc-corp"
            tenant = session.execute(select(Tenant).where(Tenant.slug == slug)).scalar_one_or_none()
            if tenant is None:
                tenant = Tenant(id=uuid.uuid4(), slug=slug, name=f"Tenant {slug}")
                session.add(tenant)
                session.flush()
            repo = DocumentRepository(session)
            doc, _created = repo.save_ingested_document(
                tenant_id=tenant.id,
                result=result,
                raw_content_for_hash=decoded_text,
                classification=clean_classification,
                department=clean_dept,
                mime_type=mime_map.get(extension, "application/octet-stream"),
                embeddings=vectors,
                grants=grants,
                request_id="web-upload",
            )
            session.commit()
            persisted = True
            doc_id = str(doc.id)

    return _to_ingest_response(
        result,
        persisted_to_db=persisted,
        document_id=doc_id,
        classification=clean_classification if persisted else None,
    )


@router.post(
    "/text",
    response_model=IngestResponse,
    responses={
        400: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Clean and chunk raw text directly",
)
def ingest_raw_text(payload: IngestTextRequest) -> IngestResponse:
    """Clean and chunk an inline text payload without reading from disk."""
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
    return {"status": "deleted", "document_id": str(parsed_id)}
