"""Tests for Celery 5-queue topology + OTel GenAI v1.37+ + Promptfoo/Garak CI Gate +
3-Plane Default-Closed Connectors + Teams Adaptive Cards/Zalo ZNS + Studio Prompt Gate + CloudEvents 1.0."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.channels import build_teams_hitl_adaptive_card, build_zalo_zns_approval_payload
from app.connectors import (
    CanonicalIdentityPrincipal,
    ExternalDocumentItem,
    plan_connector_sync_cycle,
)
from app.ecosystem import OutboundWebhookManager
from app.evaluation.red_team import run_ci_red_team_gate
from app.evaluation.regression import evaluate_alce_and_ci_quality_gate
from app.observability.tracing import DistributedRagTracer
from app.tasks.celery_app import DLQ_RETENTION_SECONDS, compute_retry_backoff_seconds, get_worker_topology_summary
from app.tasks.ingestion import IngestionIdempotencyAndDlqStore
from main import app

ROOT = Path(__file__).resolve().parent.parent


def test_celery_5_queues_dlq_14d_beat_and_job_content_sha_idempotency():
    topo = get_worker_topology_summary()
    assert set(topo["queues"]) == {
        "q_ocr_heavy",
        "q_embed_index",
        "q_acl_sync",
        "q_eval_redteam",
        "q_channel_webhooks",
        "q_dlq",
    }
    assert DLQ_RETENTION_SECONDS == 14 * 86400
    assert topo["dlq_retention_days"] == 14
    assert topo["max_retries"] == 5
    assert "periodic-acl-sync-every-5m" in topo["beat_jobs"]
    assert compute_retry_backoff_seconds(3, jitter_fn=lambda: 0.5) >= 8.0

    key = IngestionIdempotencyAndDlqStore.compute_idempotency_key({"job_id": "job-9", "file_hash_sha256": "abc123"})
    assert key == "job-9:abc123"


def test_otel_genai_v137_attributes_grafana_dashboard_and_pii_scrubbed_eval_trace():
    tracer = DistributedRagTracer()
    attrs = tracer.build_genai_span_attributes(
        operation_name="chat",
        system="fpt_token_factory",
        request_model="VN:DeepSeek-V4.1-Flash",
        input_tokens=500,
        output_tokens=120,
        residency_region="VN",
    )
    assert attrs["gen_ai.operation.name"] == "chat"
    assert attrs["gen_ai.system"] == "fpt_token_factory"
    assert attrs["gen_ai.request.model"] == "VN:DeepSeek-V4.1-Flash"
    assert attrs["gen_ai.usage.input_tokens"] == 500
    assert attrs["gen_ai.usage.output_tokens"] == 120

    scrubbed = tracer.export_pii_scrubbed_eval_trace(
        tenant_id="t-fpt",
        trace_id="0" * 32,
        question="Key sk-secret1234567890abcd của ODC-JP-01-99",
        answer="Đã xử lý",
        groundedness_score=0.98,
    )
    assert "sk-secret1234567890abcd" not in scrubbed["question_redacted"]
    assert "ODC-JP-01-99" not in scrubbed["question_redacted"]

    dash = json.loads((ROOT / "docker" / "observability" / "grafana_rag_dashboard.json").read_text(encoding="utf-8"))
    assert len(dash["panels"]) >= 8


def test_promptfoo_garak_red_team_ci_gate_and_alce_regression_gate():
    rt = run_ci_red_team_gate(min_pass_rate=0.95)
    assert rt["passed_ci_gate"] is True
    assert rt["pass_rate"] >= 0.95
    assert "promptfoo_mit_compatible" in rt["scanners"]

    ok_gate = evaluate_alce_and_ci_quality_gate(
        recall_at_5=0.90,
        mrr=0.85,
        abstention_accuracy=0.92,
        alce_citation_precision=0.95,
        alce_citation_recall=0.88,
        red_team_pass_rate=1.0,
    )
    assert ok_gate["passed_ci_gate"] is True

    bad_gate = evaluate_alce_and_ci_quality_gate(
        recall_at_5=0.90,
        mrr=0.85,
        abstention_accuracy=0.92,
        alce_citation_precision=0.50,
        alce_citation_recall=0.88,
        red_team_pass_rate=0.80,
    )
    assert bad_gate["passed_ci_gate"] is False
    assert len(bad_gate["failures"]) == 2


def test_connectors_3_planes_default_closed_quarantine_channels_studio_and_cloudevents():
    # Default-Closed ACL Quarantine: confidential doc without ACL MUST be quarantined
    plan = plan_connector_sync_cycle(
        provider="confluence",
        mode="permission_sync",
        items=[
            ExternalDocumentItem("p-ok", "confluence", "Public Guide", "Text", acl_roles=("employee",), classification="internal"),
            ExternalDocumentItem("p-missing-acl", "confluence", "HR Secret", "Salary", classification="confidential"),
        ],
        identities=[CanonicalIdentityPrincipal("u1", "entra", "a@fpt.example", ("eng",))],
        deleted_external_ids=["old-doc-1"],
    )
    assert plan["admitted_count"] == 1
    assert plan["quarantined_count"] == 1
    assert plan["quarantined"][0]["external_id"] == "p-missing-acl"

    # Teams Adaptive Card (Approve / Edit / Reject) + Zalo ZNS
    card = build_teams_hitl_adaptive_card(
        run_id="run-123",
        title="Phê duyệt Jira Ticket",
        summary="Tạo issue FPT-101",
        entra_object_id="oid-999",
        etag="etag-1",
        citations=["spec.xlsx#chunk-0"],
    )
    actions = card["attachments"][0]["content"]["actions"]
    assert [a["data"]["decision"] for a in actions] == ["approve", "edit", "reject"]

    zns = build_zalo_zns_approval_payload(
        phone_masked="091***678",
        template_id="tpl-hitl-01",
        run_id="run-123",
        action_title="Duyệt nghỉ phép",
        status_label="pending_approval",
    )
    assert zns["tracking_id"].startswith("zns-")

    # CloudEvents 1.0 envelope
    ce = OutboundWebhookManager.build_cloudevent_envelope(
        event_type="document.indexed",
        tenant_id="t-fpt",
        subject="doc-01",
        data={"chunks": 12},
    )
    assert ce["specversion"] == "1.0" and ce["type"] == "com.fpt.rag.document.indexed"

    # Governed Studio Prompt Publish CI Gate
    client = TestClient(app)
    bad_pub = client.post(
        "/api/v1/studio/prompts/publish",
        json={
            "prompt_id": "legal-v2",
            "version": "2.0.0",
            "system_template": "Strict evidence prompt...",
            "regression_recall_at_5": 0.40,
            "regression_red_team_pass_rate": 0.80,
        },
    )
    assert bad_pub.status_code == 422

    ok_pub = client.post(
        "/api/v1/studio/prompts/publish",
        json={
            "prompt_id": "legal-v2",
            "version": "2.0.0",
            "system_template": "Strict evidence prompt...",
            "regression_recall_at_5": 0.92,
            "regression_red_team_pass_rate": 1.0,
        },
    )
    assert ok_pub.status_code == 200 and ok_pub.json()["status"] == "published"
