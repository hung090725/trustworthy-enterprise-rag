"""Celery ingestion task wrapping distributed Object Storage + PostgreSQL pgvector persistence."""

from __future__ import annotations

from app.ingestion.worker import process_distributed_task
from app.tasks.celery_app import celery_app


def execute_ingestion_payload(payload: dict[str, object]) -> dict[str, object]:
    """Run one ingestion payload fetched from S3/MinIO or LocalObjectStorage."""
    doc_id, total_chunks = process_distributed_task(payload)
    return {"document_id": doc_id, "total_chunks": total_chunks, "status": "completed"}


if celery_app is not None:

    @celery_app.task(
        name="trustworthy_rag.ingest_document",
        bind=True,
        autoretry_for=(Exception,),
        retry_backoff=True,
        retry_kwargs={"max_retries": 3},
    )
    def ingest_document_task(_self, payload: dict[str, object]) -> dict[str, object]:
        return execute_ingestion_payload(payload)
else:

    class _LocalTaskShim:
        """Fallback shim when celery package is not installed."""

        @staticmethod
        def delay(payload: dict[str, object]) -> dict[str, object]:
            return execute_ingestion_payload(payload)

    ingest_document_task = _LocalTaskShim()
