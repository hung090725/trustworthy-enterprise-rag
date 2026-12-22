"""Orchestration pipeline combining Zero-Trust scanning, 3-Tier Document-Type Routing, cleaning, and chunking."""

from __future__ import annotations

from dataclasses import asdict, dataclass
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
from app.ingestion.incremental import provenance_ledger, sha256_bytes
from app.ingestion.loader import DocumentLoaderFactory, load_document
from app.ingestion.ocr import (
    DocumentRouteDecision,
    enforce_ospo_ocr_license,
    select_document_parser_tier,
)
from app.ingestion.security_scan import (
    detect_hidden_text_prompt_injection,
    sanitize_filename,
    scan_bytes_with_clamd,
    verify_file_signature,
)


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


def route_and_validate_document_bytes(
    *,
    raw_bytes: bytes,
    filename: str,
    extension: str,
    tenant_id: str,
    writer_identity: str,
    acl_snapshot: dict[str, object],
    has_text_layer: bool = True,
    has_merged_cells_or_shapes: bool = False,
    require_clamav: bool = False,
    clamd_host: str = "127.0.0.1",
    clamd_port: int = 3310,
) -> dict[str, object]:
    """Run Zero-Trust pre-ingestion gates + OSPO-verified 3-Tier parser routing + AISVS provenance."""
    safe_name = sanitize_filename(filename)
    verify_file_signature(raw_bytes, extension, safe_name)
    clam_status = (
        scan_bytes_with_clamd(
            raw_bytes,
            safe_name,
            host=clamd_host,
            port=clamd_port,
            require_clamav=True,
        )
        if require_clamav
        else {"scanned": False, "status": "optional_disabled"}
    )

    hidden_signals: list[str] = []
    if extension.lower() in {".html", ".htm", ".md", ".txt"}:
        hidden_signals = detect_hidden_text_prompt_injection(raw_bytes.decode("utf-8", errors="ignore"))

    route: DocumentRouteDecision = select_document_parser_tier(
        filename=safe_name,
        extension=extension,
        has_text_layer=has_text_layer,
        has_merged_cells_or_shapes=has_merged_cells_or_shapes,
    )
    policy = enforce_ospo_ocr_license(route.engine_id)
    doc_sha256 = sha256_bytes(raw_bytes)
    prov = provenance_ledger.append(
        tenant_id=tenant_id,
        source_object_id=safe_name,
        document_sha256=doc_sha256,
        chunk_contents=(),
        writer_identity=writer_identity,
        acl_snapshot=acl_snapshot,
        embedding_model_version=settings.gemini_embedding_model,
        chunk_strategy="structure_aware_parent_child",
        parser_tier=f"tier_{route.tier}:{policy.engine_id}",
    )
    return {
        "filename": safe_name,
        "document_sha256": doc_sha256,
        "clamav": clam_status,
        "hidden_text_signals": hidden_signals,
        "route": asdict(route),
        "ospo_license": policy.license_name,
        "provenance_hash": prov.record_hash,
    }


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
