"""Production hardening tests for observability, tasks, ecosystem, and channels subsystems."""

from __future__ import annotations

import hashlib
import hmac
import time

import httpx
import pytest

from app.channels import (
    ChannelReplayGuard,
    verify_slack_v0_signature,
    verify_telegram_secret_token,
    verify_zalo_oa_mac,
)
from app.ecosystem import OutboundWebhookManager, validate_webhook_target_url
from app.observability.tracing import (
    DistributedRagTracer,
    format_traceparent,
    parse_traceparent,
)
from app.tasks.celery_app import get_worker_topology_summary
from app.tasks.ingestion import execute_ingestion_payload, ingestion_dlq_store, replay_dead_letter


def test_observability_w3c_traceparent_slo_otlp_prometheus_and_pii_redaction():
    tracer = DistributedRagTracer(max_spans=100)
    tid = tracer.new_trace_id()
    sid = tracer.new_span_id()
    header = format_traceparent(tid, sid)
    assert parse_traceparent(header) == (tid, sid)
    assert parse_traceparent("invalid-header") is None

    with tracer.start_span(
        trace_id=tid,
        name="retrieval",
        tenant_id="tenant-obs",
        attributes={"query_preview": "Dự án ODC-JP-BANK-01 key sk-secret1234567890abcd"},
    ):
        pass

    traces = tracer.list_traces(tenant_id="tenant-obs")
    assert len(traces) == 1
    attrs = traces[0]["spans"][0]["attributes"]
    assert "sk-secret1234567890abcd" not in str(attrs)
    assert "ODC-JP-BANK-01" not in str(attrs)

    slos = tracer.compute_stage_slos(tenant_id="tenant-obs")
    assert slos["retrieval"]["count"] == 1
    assert slos["retrieval"]["error_rate"] == 0.0

    otlp = tracer.export_otlp_json(tenant_id="tenant-obs")
    assert otlp["resourceSpans"][0]["scopeSpans"][0]["spans"][0]["traceId"] == tid

    prom = tracer.export_prometheus_metrics(tenant_id="tenant-obs")
    assert 'rag_span_count{stage="retrieval"} 1' in prom
    assert 'rag_span_duration_p95_ms{stage="retrieval"}' in prom


def test_tasks_worker_topology_idempotency_and_dlq_replay():
    topo = get_worker_topology_summary()
    assert topo["acks_late"] is True
    assert topo["prefetch_multiplier"] == 1
    assert topo["max_tasks_per_child"] >= 100
    assert "ingestion.dlq" in topo["queues"]

    calls = {"n": 0}

    def _ok_processor(payload):
        calls["n"] += 1
        return ("doc-123", 4)

    payload = {
        "tenant_id": "t-idem",
        "object_key": "uploads/spec.pdf",
        "file_hash_sha256": "abc" * 20,
        "idempotency_key": f"idem-{time.time_ns()}",
    }
    first = execute_ingestion_payload(payload, processor_fn=_ok_processor)
    second = execute_ingestion_payload(payload, processor_fn=_ok_processor)
    assert first["status"] == "completed" and first["deduplicated"] is False
    assert second["status"] == "completed" and second["deduplicated"] is True
    assert calls["n"] == 1

    fail_payload = {
        "tenant_id": "t-dlq",
        "object_key": "uploads/corrupt.pdf",
        "idempotency_key": f"dlq-{time.time_ns()}",
    }

    def _failing(_p):
        raise RuntimeError("transient_s3_timeout")

    dlq_res = execute_ingestion_payload(fail_payload, max_attempts=2, processor_fn=_failing)
    assert dlq_res["status"] == "dead_lettered"
    assert dlq_res["attempts"] == 2
    assert any(item["dlq_id"] == dlq_res["dlq_id"] for item in ingestion_dlq_store.list_dlq(tenant_id="t-dlq"))

    replayed = replay_dead_letter(dlq_res["dlq_id"], processor_fn=_ok_processor)
    assert replayed["status"] == "completed"
    assert replayed["document_id"] == "doc-123"


def test_ecosystem_webhook_ssrf_guard_timestamp_hmac_and_delivery_ledger():
    for bad_url in [
        "http://127.0.0.1:8000/hook",
        "https://169.254.169.254/latest/meta-data/",
        "https://10.0.0.5/internal",
        "https://localhost/admin",
        "http://example.com/plain-http",
    ]:
        with pytest.raises(ValueError):
            validate_webhook_target_url(bad_url)

    mgr = OutboundWebhookManager()
    sub = mgr.register(
        tenant_id="t-eco",
        target_url="https://hooks.partner.example/rag-events",
        event_types=["document.indexed"],
        secret="super-secret-signing-key-1234",
    )

    captured_headers: dict[str, str] = {}
    captured_body = b""

    def _handler(request: httpx.Request) -> httpx.Response:
        nonlocal captured_body
        captured_headers.update(dict(request.headers))
        captured_body = request.content
        return httpx.Response(200, json={"ok": True})

    client = httpx.Client(transport=httpx.MockTransport(_handler))
    records = mgr.dispatch_event(
        tenant_id="t-eco",
        event_type="document.indexed",
        data={"document_id": "d-1"},
        http_client=client,
    )
    assert len(records) == 1 and records[0].delivered is True
    ts = int(captured_headers["x-rag-timestamp"])
    sig = captured_headers["x-rag-signature"]
    assert mgr.verify_signed_payload("super-secret-signing-key-1234", captured_body, sig, timestamp=ts, now=ts + 10)
    # Expired replay outside 5-minute window must fail
    assert not mgr.verify_signed_payload("super-secret-signing-key-1234", captured_body, sig, timestamp=ts, now=ts + 600)
    assert len(mgr.list_deliveries("t-eco")) == 1
    assert mgr.unregister(tenant_id="t-eco", webhook_id=sub.webhook_id) is True


def test_channels_slack_v0_telegram_zalo_mac_and_replay_dedup():
    raw = b'{"event_id":"Ev123","text":"ping"}'
    now = 1_760_000_000
    secret = "slack-signing-secret"
    sig = "v0=" + hmac.new(secret.encode(), f"v0:{now}:".encode() + raw, hashlib.sha256).hexdigest()
    assert verify_slack_v0_signature(secret, str(now), raw, sig, now=now + 30) is True
    assert verify_slack_v0_signature(secret, str(now), raw, sig, now=now + 900) is False

    assert verify_telegram_secret_token("tg-token-999", "tg-token-999") is True
    assert verify_telegram_secret_token("tg-token-999", "wrong") is False

    zalo_mac = "mac=" + hashlib.sha256(b"app1" + raw + b"1760000000" + b"oa_sec").hexdigest()
    assert verify_zalo_oa_mac("app1", raw, "1760000000", "oa_sec", zalo_mac) is True
    assert verify_zalo_oa_mac("app1", raw, "1760000000", "oa_sec", "mac=bad") is False

    guard = ChannelReplayGuard(max_entries=10, ttl_seconds=60)
    assert guard.is_duplicate_and_record("slack", "Ev123", now=1000.0) is False
    assert guard.is_duplicate_and_record("slack", "Ev123", now=1010.0) is True
    # After TTL expiry, same event ID is no longer blocked
    assert guard.is_duplicate_and_record("slack", "Ev123", now=1070.0) is False
