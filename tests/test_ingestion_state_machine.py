"""Tests for Phase 3 Document Ingestion State Machine & Reliability."""

import pytest

from app.ingestion.state_machine import (
    IngestionJobManager,
    IngestionState,
    InvalidStateTransitionError,
)


def test_idempotency_and_duplicate_job_protection() -> None:
    mgr = IngestionJobManager(max_workers=1)
    try:
        j1, created1 = mgr.enqueue(tenant_id="t1", source_file="hr.pdf", idempotency_key="sha256-abc")
        j2, created2 = mgr.enqueue(tenant_id="t1", source_file="hr.pdf", idempotency_key="sha256-abc")
        j3, created3 = mgr.enqueue(tenant_id="t2", source_file="hr.pdf", idempotency_key="sha256-abc")

        assert created1 is True
        assert created2 is False
        assert j1.job_id == j2.job_id
        assert created3 is True
        assert j3.job_id != j1.job_id
    finally:
        mgr.shutdown()


def test_retry_exhaustion_moves_job_to_dead_letter() -> None:
    mgr = IngestionJobManager(max_workers=1)
    try:
        job, _ = mgr.enqueue(tenant_id="t1", source_file="bad.pdf", idempotency_key="k-fail", max_retries=2)

        def always_fail(_record):
            raise RuntimeError("transient parser error")

        final = mgr.run_with_retries(job.job_id, always_fail)
        assert final.state == IngestionState.DEAD_LETTER
        assert final.attempt == 2
        assert "transient parser error" in (final.last_error or "")

        with pytest.raises(InvalidStateTransitionError):
            mgr.retry(job.job_id)

        replayed = mgr.retry(job.job_id, allow_dead_letter_replay=True)
        assert replayed.state == IngestionState.QUEUED
    finally:
        mgr.shutdown()


def test_partial_failure_recovery_and_background_execution() -> None:
    mgr = IngestionJobManager(max_workers=2)
    try:
        job, _ = mgr.enqueue(tenant_id="t1", source_file="policy.docx", idempotency_key="k-recover", max_retries=3)
        attempts = {"count": 0}

        def flaky_worker(record):
            attempts["count"] += 1
            if attempts["count"] == 1:
                mgr.transition(
                    record.job_id,
                    IngestionState.FAILED,
                    error="embedding timeout",
                    processed_chunks=3,
                    total_chunks=5,
                )
                # Re-queue manually from partial checkpoint
                raise RuntimeError("ignored")
            assert record.processed_chunks == 3
            return ("doc-123", 5)

        # Direct step-by-step partial recovery test
        running = mgr.transition(job.job_id, IngestionState.RUNNING)
        failed = mgr.record_failure(running.job_id, "embedding timeout", processed_chunks=3, total_chunks=5)
        assert failed.state == IngestionState.FAILED
        assert failed.processed_chunks == 3
        mgr.retry(job.job_id)

        future = mgr.submit_background(job.job_id, lambda r: ("doc-123", r.total_chunks))
        done = future.result(timeout=5)
        assert done.state == IngestionState.COMPLETED
        assert done.processed_chunks == 5
        assert done.document_id == "doc-123"
        assert mgr.get_metrics("t1")["completed"] == 1
    finally:
        mgr.shutdown()


def test_job_cancellation_prevents_further_execution() -> None:
    mgr = IngestionJobManager(max_workers=1)
    try:
        job, _ = mgr.enqueue(tenant_id="t1", source_file="cancel.txt", idempotency_key="k-cancel")
        cancelled = mgr.cancel(job.job_id)
        assert cancelled.state == IngestionState.CANCELLED

        with pytest.raises(InvalidStateTransitionError):
            mgr.transition(job.job_id, IngestionState.RUNNING)
    finally:
        mgr.shutdown()
