"""Orchestration pipeline combining document loading, cleaning, and chunking."""

from dataclasses import dataclass
from pathlib import Path

from app.core.config import settings
from app.core.exceptions import EmptyDocumentError
from app.ingestion.chunker import (
    StructuredChunk,
    TextChunk,
    chunk_structured_document,
    chunk_text,
    validate_chunk_config,
)
from app.ingestion.cleaner import clean_text
from app.ingestion.loader import DocumentLoaderFactory, load_document


@dataclass(frozen=True)
class IngestionResult:
    """Complete output of an ingestion pipeline run."""

    source_file: str
    original_char_count: int
    cleaned_char_count: int
    total_chunks: int
    chunk_size: int
    chunk_overlap: int
    chunks: list[TextChunk] | list[StructuredChunk]


class IngestionPipeline:
    """Coordinates Loader -> Cleaner -> Chunker for files or raw text."""

    def __init__(self, loader_factory: DocumentLoaderFactory | None = None) -> None:
        self.loader_factory = loader_factory or DocumentLoaderFactory()

    def process_file(
        self,
        file_path: str | Path,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        allowed_dir: Path | None = None,
        chunk_strategy: str = "fixed",
    ) -> IngestionResult:
        """Load, clean, and chunk a document file from disk."""
        resolved_size = chunk_size if chunk_size is not None else settings.default_chunk_size
        resolved_overlap = chunk_overlap if chunk_overlap is not None else settings.default_chunk_overlap
        validate_chunk_config(resolved_size, resolved_overlap)

        loaded = load_document(file_path, factory=self.loader_factory, allowed_dir=allowed_dir)
        return self.process_raw_text(
            raw_text=loaded.content,
            source_file=loaded.source_file,
            chunk_size=resolved_size,
            chunk_overlap=resolved_overlap,
            chunk_strategy=chunk_strategy,
        )

    def process_raw_text(
        self,
        raw_text: str,
        source_file: str,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
        chunk_strategy: str = "fixed",
    ) -> IngestionResult:
        """Clean and chunk an already-loaded text string."""
        resolved_size = chunk_size if chunk_size is not None else settings.default_chunk_size
        resolved_overlap = chunk_overlap if chunk_overlap is not None else settings.default_chunk_overlap
        validate_chunk_config(resolved_size, resolved_overlap)

        if not raw_text or not raw_text.strip():
            raise EmptyDocumentError(f"Document '{source_file}' is empty or contains only whitespace.")

        cleaned = clean_text(raw_text)
        if not cleaned:
            raise EmptyDocumentError(f"Document '{source_file}' became empty after cleaning.")

        if chunk_strategy == "fixed":
            chunks: list[TextChunk] | list[StructuredChunk] = chunk_text(
                text=cleaned,
                source_file=source_file,
                chunk_size=resolved_size,
                chunk_overlap=resolved_overlap,
            )
        else:
            chunks = chunk_structured_document(
                text=cleaned,
                source_file=source_file,
                chunk_size=resolved_size,
                chunk_overlap=resolved_overlap,
                strategy=chunk_strategy,
            )

        return IngestionResult(
            source_file=source_file,
            original_char_count=len(raw_text),
            cleaned_char_count=len(cleaned),
            total_chunks=len(chunks),
            chunk_size=resolved_size,
            chunk_overlap=resolved_overlap,
            chunks=chunks,
        )
