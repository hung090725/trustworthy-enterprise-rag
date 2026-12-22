"""Production Ingestion Task Runner with Idempotency Guard, Bounded Retries & Dead-Letter Queue (DLQ)."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import threading
import uuid

from app.ingestion.worker import process_distributed_task
from app.tasks.celery_app import celery_app


@dataclass(frozen=True)
class DeadLetterRecord:
    dlq_id: str
    idempotency_key: str
    tenant_id: str
    payload: dict[str, object]
    error_type: str
    error_message: str
    attempts: int
    failed_at: str


class IngestionIdempotencyAndDlqStore:
    """Thread-safe idempotency tracker and Dead-Letter Queue for at-least-once worker delivery."""

    def __init__(self, max_completed: int = 2000, max_dlq: int = 500) -> None:
        self._lock = threading.Lock()
        self._completed: dict[str, dict[str, object]] = {}
        self._completed_order: deque[str] = deque(maxlen=max_completed)
        self._dlq: dict[str, DeadLetterRecord] = {}
        self._dlq_order: deque[str] = deque(maxlen=max_dlq)

    @staticmethod
    def compute_idempotency_key(payload: dict[str, object]) -> str:
        explicit = str(payload.get("idempotency_key", "")).strip()
        if explicit:
            return explicit
        job_id = str(payload.get("job_id", "")).strip()
        content_sha = str(payload.get("file_hash_sha256", "")).strip()
        if job_id and content_sha:
            return f"{job_id}:{content_sha}"
        canonical = json.dumps(
            {
                "tenant_id": payload.get("tenant_id", ""),
                "object_key": payload.get("object_key", ""),
                "file_hash_sha256": content_sha,
                "filename": payload.get("filename", ""),
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:32]

    def get_completed(self, key: str) -> dict[str, object] | None:
        with self._lock:
            res = self._completed.get(key)
            return dict(res) if res is not None else None

    def mark_completed(self, key: str, result: dict[str, object]) -> None:
        with self._lock:
            if key not in self._completed and len(self._completed_order) == self._completed_order.maxlen:
                oldest = self._completed_order.popleft()
                self._completed.pop(oldest, None)
            self._completed[key] = dict(result)
            self._completed_order.append(key)

    def push_dlq(
        self,
        *,
        idempotency_key: str,
        payload: dict[str, object],
        error: Exception,
        attempts: int,
    ) -> DeadLetterRecord:
        rec = DeadLetterRecord(
            dlq_id=str(uuid.uuid4()),
            idempotency_key=idempotency_key,
            tenant_id=str(payload.get("tenant_id", "unknown")),
            payload=dict(payload),
            error_type=type(error).__name__,
            error_message=str(error)[:400],
            attempts=attempts,
            failed_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            if len(self._dlq_order) == self._dlq_order.maxlen:
                oldest = self._dlq_order.popleft()
                self._dlq.pop(oldest, None)
            self._dlq[rec.dlq_id] = rec
            self._dlq_order.append(rec.dlq_id)
        return rec

    def list_dlq(self, *, tenant_id: str | None = None) -> list[dict[str, object]]:
        with self._lock:
            items = [
                asdict(r)
                for r in self._dlq.values()
                if tenant_id is None or r.tenant_id == tenant_id
            ]
        return items

    def pop_dlq(self, dlq_id: str) -> DeadLetterRecord | None:
        with self._lock:
            return self._dlq.pop(dlq_id, None)


ingestion_dlq_store = IngestionIdempotencyAndDlqStore()


def execute_ingestion_payload(
    payload: dict[str, object],
    *,
    max_attempts: int = 1,
    processor_fn=process_distributed_task,
) -> dict[str, object]:
    """Run one ingestion payload with idempotency deduplication and DLQ capture on terminal failure."""
    idem_key = ingestion_dlq_store.compute_idempotency_key(payload)
    cached = ingestion_dlq_store.get_completed(idem_key)
    if cached is not None:
        return {**cached, "deduplicated": True, "idempotency_key": idem_key}

    last_exc: Exception | None = None
    attempts = max(1, int(max_attempts))
    for attempt in range(1, attempts + 1):
        try:
            doc_id, total_chunks = processor_fn(payload)
            result = {
                "document_id": doc_id,
                "total_chunks": total_chunks,
                "status": "completed",
                "idempotency_key": idem_key,
                "deduplicated": False,
            }
            ingestion_dlq_store.mark_completed(idem_key, result)
            return result
        except Exception as exc:
            last_exc = exc
            if attempt >= attempts:
                dlq_rec = ingestion_dlq_store.push_dlq(
                    idempotency_key=idem_key,
                    payload=payload,
                    error=exc,
                    attempts=attempt,
                )
                return {
                    "status": "dead_lettered",
                    "dlq_id": dlq_rec.dlq_id,
                    "idempotency_key": idem_key,
                    "error_type": dlq_rec.error_type,
                    "attempts": attempt,
                }
    assert last_exc is not None  # pragma: no cover
    raise last_exc


def replay_dead_letter(dlq_id: str, *, processor_fn=process_distributed_task) -> dict[str, object]:
    """Replay a previously dead-lettered ingestion job."""
    rec = ingestion_dlq_store.pop_dlq(dlq_id)
    if rec is None:
        raise KeyError(f"Dead-letter entry '{dlq_id}' not found.")
    return execute_ingestion_payload(rec.payload, max_attempts=1, processor_fn=processor_fn)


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
