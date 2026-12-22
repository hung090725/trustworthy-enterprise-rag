"""Standalone distributed ingestion worker consuming jobs from Valkey/Redis + Object Storage.

Run in a separate container or process:
    python -m app.ingestion.worker
"""

from __future__ import annotations

import logging
import time
import uuid

from sqlalchemy import select

from app.ai.batching import embed_texts_in_batches
from app.ai.factory import create_embedding_provider
from app.core.config import settings
from app.db.models import Tenant
from app.db.repository import DocumentRepository
from app.db.session import get_session_factory
from app.ingestion.loader import extract_text_from_bytes
from app.ingestion.object_storage import ObjectStorage, get_object_storage
from app.ingestion.pipeline import IngestionPipeline
from app.ingestion.state_machine import IngestionJobManager, IngestionState

logger = logging.getLogger(__name__)


def process_distributed_task(
    task: dict[str, object],
    *,
    storage: ObjectStorage | None = None,
    job_manager: IngestionJobManager | None = None,
) -> tuple[str | None, int]:
    """Execute one distributed ingestion payload fetched from Object Storage."""
    active_storage = storage or get_object_storage()
    object_key = str(task["object_key"])
    filename = str(task["source_file"])
    extension = str(task["extension"])
    chunk_size = int(task.get("chunk_size", settings.default_chunk_size))
    chunk_overlap = int(task.get("chunk_overlap", settings.default_chunk_overlap))
    chunk_strategy = str(task.get("chunk_strategy", "fixed"))
    enable_ocr = bool(task.get("enable_ocr", False))
    persist_to_db = bool(task.get("persist_to_db", False))
    tenant_slug = str(task.get("tenant_slug", "abc-corp")).strip().lower() or "abc-corp"
    classification = str(task.get("classification", "internal"))
    department = task.get("department")
    user_id_raw = task.get("user_id")
    job_id = str(task.get("job_id", ""))

    if job_manager is not None and job_id and job_manager.get(job_id) is not None:
        job_manager.transition(job_id, IngestionState.RUNNING)

    raw_bytes = active_storage.get_bytes(object_key)
    txt = extract_text_from_bytes(raw_bytes, extension, filename, enable_ocr=enable_ocr)
    res = IngestionPipeline().process_raw_text(
        raw_text=txt,
        source_file=filename,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        chunk_strategy=chunk_strategy,
    )

    created_doc_id: str | None = None
    if persist_to_db and settings.database_url:
        vecs = embed_texts_in_batches(create_embedding_provider(), [c.content for c in res.chunks])
        SessionLocal = get_session_factory()
        with SessionLocal() as session:
            t_row = session.execute(select(Tenant).where(Tenant.slug == tenant_slug)).scalar_one_or_none()
            if t_row is not None:
                parsed_user_id: uuid.UUID | None = None
                if user_id_raw:
                    try:
                        parsed_user_id = uuid.UUID(str(user_id_raw))
                    except ValueError:
                        parsed_user_id = None
                d_obj, _ = DocumentRepository(session).save_ingested_document(
                    tenant_id=t_row.id,
                    result=res,
                    raw_content_for_hash=txt,
                    classification=classification,
                    department=str(department) if department else None,
                    created_by_user_id=parsed_user_id,
                    embeddings=vecs,
                    request_id=f"worker-{job_id or 'bg'}",
                )
                session.commit()
                created_doc_id = str(d_obj.id)

    if job_manager is not None and job_id and job_manager.get(job_id) is not None:
        job_manager.transition(
            job_id,
            IngestionState.COMPLETED,
            document_id=created_doc_id,
            total_chunks=res.total_chunks,
            processed_chunks=res.total_chunks,
        )
    return created_doc_id, res.total_chunks


def run_once(*, queue_key: str = "ingestion:queue") -> bool:
    """Pop and process a single queued task. Returns True if a task was processed."""
    task = IngestionJobManager.pop_distributed_task(queue_key=queue_key)
    if task is None:
        return False
    process_distributed_task(task)
    return True


def run_forever(*, poll_interval_seconds: float = 0.5, queue_key: str = "ingestion:queue") -> None:
    """Continuously poll Valkey/Redis queue and process distributed ingestion jobs."""
    logger.info("Starting distributed ingestion worker on queue=%s", queue_key)
    while True:
        try:
            processed = run_once(queue_key=queue_key)
            if not processed:
                time.sleep(poll_interval_seconds)
        except KeyboardInterrupt:
            logger.info("Ingestion worker shutting down gracefully.")
            break
        except Exception as exc:
            logger.exception("Distributed ingestion worker failed: %s", type(exc).__name__)
            time.sleep(poll_interval_seconds)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    run_forever()
