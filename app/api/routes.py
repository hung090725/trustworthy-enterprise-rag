"""API route handlers for the Document Ingestion & Chunking module."""

from pathlib import Path

from fastapi import APIRouter, File, Form, UploadFile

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
    DocumentReadError,
    EmptyDocumentError,
    UnsupportedFormatError,
)
from app.ingestion.chunker import validate_chunk_config
from app.ingestion.pipeline import IngestionPipeline, IngestionResult

router = APIRouter(prefix="/api/v1/ingestion", tags=["Document Ingestion"])


def _to_ingest_response(result: IngestionResult) -> IngestResponse:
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
    )


def _resolve_safe_document_path(raw_file_path: str, allowed_dir: Path) -> Path:
    """Resolve requested path inside allowed_dir to prevent path traversal attacks."""
    base_dir = allowed_dir.resolve()
    requested = Path(raw_file_path)
    candidate = requested.resolve() if requested.is_absolute() else (base_dir / requested).resolve()

    if not candidate.is_relative_to(base_dir):
        raise AccessDeniedPathError(
            "Requested file path is outside the allowed document directory."
        )
    return candidate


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
    )
    return _to_ingest_response(result)


@router.post(
    "/upload",
    response_model=IngestResponse,
    responses={
        400: {"model": ErrorResponse},
        415: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Upload and ingest a UTF-8 TXT document",
)
async def upload_and_ingest_document(
    file: UploadFile = File(..., description="UTF-8 encoded .txt file"),
    chunk_size: int | None = Form(default=None, description="Optional chunk size (> 0)"),
    chunk_overlap: int | None = Form(default=None, description="Optional chunk overlap (>= 0)"),
) -> IngestResponse:
    """Upload a .txt file via multipart/form-data, clean its text, and return chunks."""
    resolved_size = chunk_size if chunk_size is not None else settings.default_chunk_size
    resolved_overlap = chunk_overlap if chunk_overlap is not None else settings.default_chunk_overlap
    validate_chunk_config(resolved_size, resolved_overlap)

    filename = Path(file.filename or "").name
    if not filename:
        raise DocumentReadError("Uploaded file must have a valid filename.")

    extension = Path(filename).suffix.lower()
    if extension not in settings.allowed_extensions:
        raise UnsupportedFormatError(
            f"Unsupported file format '{extension or 'none'}'. Supported formats: {', '.join(settings.allowed_extensions)}"
        )

    raw_bytes = await file.read()
    if len(raw_bytes) == 0:
        raise EmptyDocumentError(f"Uploaded file '{filename}' is empty (0 bytes).")

    if len(raw_bytes) > settings.max_file_size_bytes:
        raise DocumentReadError(
            f"Uploaded file '{filename}' exceeds maximum allowed size ({settings.max_file_size_bytes} bytes)."
        )

    try:
        decoded_text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentReadError(f"Failed to decode uploaded file '{filename}' as UTF-8: {exc}") from exc

    pipeline = IngestionPipeline()
    result = pipeline.process_raw_text(
        raw_text=decoded_text,
        source_file=filename,
        chunk_size=resolved_size,
        chunk_overlap=resolved_overlap,
    )
    return _to_ingest_response(result)


@router.post(
    "/text",
    response_model=IngestResponse,
    responses={
        400: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
    summary="Clean and chunk raw text directly",
)
def ingest_raw_text(payload: IngestTextRequest) -> IngestResponse:
    """Clean and chunk an inline text payload without reading from disk."""
    safe_source = Path(payload.source_file).name or "inline_input.txt"
    pipeline = IngestionPipeline()
    result = pipeline.process_raw_text(
        raw_text=payload.content,
        source_file=safe_source,
        chunk_size=payload.chunk_size,
        chunk_overlap=payload.chunk_overlap,
    )
    return _to_ingest_response(result)
