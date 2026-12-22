"""Pydantic request and response schemas for the Document Ingestion API."""

from pathlib import Path
from pydantic import BaseModel, Field, field_validator


class ChunkMetadataSchema(BaseModel):
    """Schema representing a single processed text chunk with provenance metadata."""

    source_file: str = Field(..., description="Original document file name (no personal path exposure).")
    chunk_index: int = Field(..., ge=0, description="Zero-based sequential index of the chunk.")
    content: str = Field(..., description="Cleaned text content of the chunk.")
    start_position: int = Field(..., ge=0, description="Start character offset in the cleaned document.")
    end_position: int = Field(..., ge=0, description="End character offset in the cleaned document.")


class IngestFileRequest(BaseModel):
    """Request payload for ingesting a document stored inside the configured data directory."""

    file_path: str = Field(..., min_length=1, description="Relative file name or path inside data_dir.")
    chunk_size: int | None = Field(default=None, description="Maximum characters per chunk (must be > 0).")
    chunk_overlap: int | None = Field(
        default=None,
        description="Overlapping characters between adjacent chunks (0 <= overlap < chunk_size).",
    )


class IngestTextRequest(BaseModel):
    """Request payload for cleaning and chunking raw text directly."""

    source_file: str = Field(default="inline_input.txt", min_length=1, max_length=255, description="Logical source name.")
    content: str = Field(..., description="Raw document text to clean and chunk.")
    chunk_size: int | None = Field(default=None, description="Maximum characters per chunk (must be > 0).")
    chunk_overlap: int | None = Field(
        default=None,
        description="Overlapping characters between adjacent chunks (0 <= overlap < chunk_size).",
    )

    @field_validator("source_file")
    @classmethod
    def validate_source_file(cls, value: str) -> str:
        if "\x00" in value or not value.strip():
            raise ValueError("source_file must not be empty, whitespace-only, or contain null bytes.")
        # Normalize backslashes so Windows-style traversal segments are stripped consistently on all OSes
        safe_name = Path(value.replace("\\", "/")).name.strip()
        if not safe_name or safe_name in {".", ".."}:
            raise ValueError("source_file must contain a valid file name.")
        return safe_name


class IngestResponse(BaseModel):
    """Response payload returned after successful document ingestion and chunking."""

    source_file: str
    original_char_count: int
    cleaned_char_count: int
    total_chunks: int
    chunk_size: int
    chunk_overlap: int
    chunks: list[ChunkMetadataSchema]
    persisted_to_db: bool = False
    document_id: str | None = None
    classification: str | None = None
    job_id: str | None = None
    job_status: str = "completed"


class DocumentListResponse(BaseModel):
    """Response listing available documents in the configured data directory."""

    data_dir: str
    documents: list[str]


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    app_name: str
    version: str
    module: str


class ErrorResponse(BaseModel):
    """Standardized structured error response aligned with RFC 7807 ProblemDetails."""

    error_code: str
    message: str
    detail: str | list[dict] | None = None
    type: str = "about:blank"
    title: str | None = None
    status: int | None = None
    instance: str | None = None
