"""Ingestion Reliability State Machine, Idempotency, Retry/Dead-Letter, and In-Process Background Runner."""

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from enum import Enum
import json
import threading
import uuid


class IngestionState(str, Enum):
    """Lifecycle states for a document ingestion job."""

    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    DEAD_LETTER = "dead_letter"
    CANCELLED = "cancelled"


ALLOWED_TRANSITIONS: dict[IngestionState, frozenset[IngestionState]] = {
    IngestionState.QUEUED: frozenset({IngestionState.RUNNING, IngestionState.CANCELLED}),
    IngestionState.RUNNING: frozenset(
        {IngestionState.COMPLETED, IngestionState.FAILED, IngestionState.CANCELLED}
    ),
    IngestionState.FAILED: frozenset(
        {IngestionState.QUEUED, IngestionState.DEAD_LETTER, IngestionState.CANCELLED}
    ),
    IngestionState.COMPLETED: frozenset(),
    IngestionState.DEAD_LETTER: frozenset({IngestionState.QUEUED}),
    IngestionState.CANCELLED: frozenset(),
}


class InvalidStateTransitionError(ValueError):
    """Raised when an ingestion job attempts an illegal state transition."""


@dataclass(frozen=True)
class IngestionJobRecord:
    """Immutable snapshot of an ingestion job's reliability and progress state."""

    job_id: str
    tenant_id: str
    source_file: str
    idempotency_key: str
    state: IngestionState
    attempt: int = 0
    max_retries: int = 3
    total_chunks: int = 0
    processed_chunks: int = 0
    last_error: str | None = None
    document_id: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None


class IngestionJobManager:
    """Thread-safe in-process ingestion state machine with bounded background execution.

    Provides idempotency deduplication, duplicate job protection, retry limits,
    dead-letter handling, cancellation, partial-failure checkpointing, and monitoring
    without introducing an external distributed queue.
    """

    def __init__(self, max_workers: int = 2) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, IngestionJobRecord] = {}
        self._idempotency_index: dict[tuple[str, str], str] = {}
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="ingest-worker")

    def enqueue(
        self,
        *,
        tenant_id: str,
        source_file: str,
        idempotency_key: str,
        max_retries: int = 3,
    ) -> tuple[IngestionJobRecord, bool]:
        """Enqueue a new job or return an existing non-cancelled job for (tenant_id, idempotency_key)."""
        if max_retries < 1:
            raise ValueError("max_retries must be >= 1.")

        key = (tenant_id, idempotency_key)
        now = datetime.now(timezone.utc)
        with self._lock:
            existing_id = self._idempotency_index.get(key)
            if existing_id is not None:
                existing = self._jobs[existing_id]
                if existing.state != IngestionState.CANCELLED:
                    return existing, False

            job_id = str(uuid.uuid4())
            record = IngestionJobRecord(
                job_id=job_id,
                tenant_id=tenant_id,
                source_file=source_file,
                idempotency_key=idempotency_key,
                state=IngestionState.QUEUED,
                attempt=0,
                max_retries=max_retries,
                created_at=now,
                updated_at=now,
            )
            self._jobs[job_id] = record
            self._idempotency_index[key] = job_id
            return record, True

    def get(self, job_id: str) -> IngestionJobRecord | None:
        with self._lock:
            return self._jobs.get(job_id)

    def transition(
        self,
        job_id: str,
        target: IngestionState,
        *,
        error: str | None = None,
        processed_chunks: int | None = None,
        total_chunks: int | None = None,
        document_id: str | None = None,
    ) -> IngestionJobRecord:
        """Validate and apply a state transition."""
        now = datetime.now(timezone.utc)
        with self._lock:
            current = self._jobs.get(job_id)
            if current is None:
                raise KeyError(f"Unknown ingestion job: {job_id}")
            if target not in ALLOWED_TRANSITIONS[current.state]:
                raise InvalidStateTransitionError(
                    f"Cannot transition ingestion job {job_id} from '{current.state.value}' to '{target.value}'."
                )

            attempt = current.attempt + 1 if target == IngestionState.RUNNING else current.attempt
            started_at = current.started_at or (now if target == IngestionState.RUNNING else None)
            completed_at = (
                now
                if target in {IngestionState.COMPLETED, IngestionState.DEAD_LETTER, IngestionState.CANCELLED}
                else None
            )
            updated = replace(
                current,
                state=target,
                attempt=attempt,
                last_error=error if error is not None else (None if target == IngestionState.COMPLETED else current.last_error),
                processed_chunks=processed_chunks if processed_chunks is not None else current.processed_chunks,
                total_chunks=total_chunks if total_chunks is not None else current.total_chunks,
                document_id=document_id if document_id is not None else current.document_id,
                updated_at=now,
                started_at=started_at,
                completed_at=completed_at,
            )
            self._jobs[job_id] = updated
            return updated

    def record_failure(
        self,
        job_id: str,
        error: str,
        *,
        processed_chunks: int | None = None,
        total_chunks: int | None = None,
    ) -> IngestionJobRecord:
        """Mark running job as FAILED and move to DEAD_LETTER if retry budget is exhausted."""
        failed = self.transition(
            job_id,
            IngestionState.FAILED,
            error=error,
            processed_chunks=processed_chunks,
            total_chunks=total_chunks,
        )
        if failed.attempt >= failed.max_retries:
            return self.transition(job_id, IngestionState.DEAD_LETTER, error=error)
        return failed

    def retry(self, job_id: str, *, allow_dead_letter_replay: bool = False) -> IngestionJobRecord:
        """Re-queue a FAILED job (or DEAD_LETTER if replay is explicitly enabled)."""
        current = self.get(job_id)
        if current is None:
            raise KeyError(f"Unknown ingestion job: {job_id}")
        if current.state == IngestionState.DEAD_LETTER and not allow_dead_letter_replay:
            raise InvalidStateTransitionError(
                f"Job {job_id} is in dead_letter; pass allow_dead_letter_replay=True to replay."
            )
        return self.transition(job_id, IngestionState.QUEUED)

    def cancel(self, job_id: str) -> IngestionJobRecord:
        """Cancel a queued, running, or failed job."""
        return self.transition(job_id, IngestionState.CANCELLED, error="Cancelled by caller.")

    def run_with_retries(
        self,
        job_id: str,
        worker_fn: Callable[[IngestionJobRecord], tuple[str | None, int]],
    ) -> IngestionJobRecord:
        """Execute worker_fn(job) -> (document_id, total_chunks) with automatic retry & dead-lettering."""
        while True:
            current = self.get(job_id)
            if current is None:
                raise KeyError(f"Unknown ingestion job: {job_id}")
            if current.state == IngestionState.CANCELLED:
                return current
            if current.state != IngestionState.QUEUED:
                return current

            running = self.transition(job_id, IngestionState.RUNNING)
            try:
                doc_id, total_chunks = worker_fn(running)
                latest = self.get(job_id)
                if latest is not None and latest.state == IngestionState.CANCELLED:
                    return latest
                return self.transition(
                    job_id,
                    IngestionState.COMPLETED,
                    document_id=doc_id,
                    total_chunks=total_chunks,
                    processed_chunks=total_chunks,
                )
            except Exception as exc:
                latest = self.get(job_id)
                if latest is not None and latest.state == IngestionState.CANCELLED:
                    return latest
                after_fail = self.record_failure(job_id, str(exc))
                if after_fail.state == IngestionState.DEAD_LETTER:
                    return after_fail
                self.retry(job_id)

    def submit_background(
        self,
        job_id: str,
        worker_fn: Callable[[IngestionJobRecord], tuple[str | None, int]],
    ) -> Future[IngestionJobRecord]:
        """Submit job execution to the bounded in-process ThreadPoolExecutor."""
        return self._executor.submit(self.run_with_retries, job_id, worker_fn)

    @staticmethod
    def enqueue_distributed_task(payload: dict[str, object], *, queue_key: str = "ingestion:queue") -> int:
        """Push an ingestion job payload onto the Valkey/Redis distributed worker queue."""
        from app.core.distributed_store import get_distributed_store

        return get_distributed_store().lpush(queue_key, json.dumps(payload, ensure_ascii=False))

    @staticmethod
    def pop_distributed_task(*, queue_key: str = "ingestion:queue") -> dict[str, object] | None:
        """Pop the oldest ingestion job payload from the Valkey/Redis distributed worker queue."""
        from app.core.distributed_store import get_distributed_store

        raw = get_distributed_store().rpop(queue_key)
        if raw is None:
            return None
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else None

    @staticmethod
    def distributed_queue_depth(*, queue_key: str = "ingestion:queue") -> int:
        """Return number of pending tasks in the distributed queue."""
        from app.core.distributed_store import get_distributed_store

        return get_distributed_store().llen(queue_key)

    def get_metrics(self, tenant_id: str | None = None) -> dict[str, int]:
        """Return per-state job counts for monitoring."""
        counts = {state.value: 0 for state in IngestionState}
        with self._lock:
            for job in self._jobs.values():
                if tenant_id is not None and job.tenant_id != tenant_id:
                    continue
                counts[job.state.value] += 1
        return counts

    def shutdown(self, wait: bool = True) -> None:
        self._executor.shutdown(wait=wait)


class IngestionEventType(str, Enum):
    """Canonical event subjects for NATS JetStream / Kafka incremental ingestion pipelines."""

    FILE_UPLOADED = "file.uploaded"
    MALWARE_SCANNED = "malware.scanned"
    PARSED = "parsed"
    DIFF_CHECKED = "diff_checked"
    EMBEDDED = "embedded"
    INDEXED = "indexed"


@dataclass(frozen=True)
class IngestionPipelineEvent:
    event_id: str
    subject: str
    tenant_id: str
    job_id: str
    timestamp: str
    payload: dict[str, object]


class IngestionEventBus:
    """In-process + Valkey/NATS-compatible event bus tracking incremental indexing stages."""

    def __init__(self, max_events: int = 500) -> None:
        self._lock = threading.Lock()
        self._max = max_events
        self._events: list[IngestionPipelineEvent] = []

    def publish(
        self,
        *,
        event_type: IngestionEventType,
        tenant_id: str,
        job_id: str,
        payload: dict[str, object] | None = None,
    ) -> IngestionPipelineEvent:
        ev = IngestionPipelineEvent(
            event_id=str(uuid.uuid4()),
            subject=event_type.value,
            tenant_id=tenant_id,
            job_id=job_id,
            timestamp=datetime.now(timezone.utc).isoformat(),
            payload=dict(payload or {}),
        )
        with self._lock:
            self._events.append(ev)
            if len(self._events) > self._max:
                self._events = self._events[-self._max :]
        return ev

    def list_events(self, *, tenant_id: str, job_id: str | None = None) -> list[IngestionPipelineEvent]:
        with self._lock:
            return [
                e for e in self._events
                if e.tenant_id == tenant_id and (job_id is None or e.job_id == job_id)
            ]


ingestion_event_bus = IngestionEventBus()
