"""Tests for DevSecOps Hardening: Shadow DOM Widget, Python/TS SDK (traceparent/Idempotency/SSE),
Hardened UID 10001 Dockerfile, 6-Gate SLSA CI/CD, PSS-Restricted Helm Chart & Air-Gapped ODC Bundle."""

from __future__ import annotations

from pathlib import Path

import httpx

from sdk.python.trustworthy_rag_sdk import TrustworthyRagClient, generate_traceparent

ROOT = Path(__file__).resolve().parent.parent


def test_shadow_dom_widget_and_python_ts_sdk_traceparent_idempotency_sse():
    widget_js = (ROOT / "app" / "static" / "widget.js").read_text(encoding="utf-8")
    assert "attachShadow" in widget_js
    assert "trustworthy-rag-widget" in widget_js
    assert "EU AI Act Art.50" in widget_js
    assert "traceparent" in widget_js
    assert "Idempotency-Key" in widget_js

    tp = generate_traceparent()
    assert tp.startswith("00-") and tp.endswith("-01") and len(tp) == 55

    seen_headers: dict[str, str] = {}

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_headers.update(dict(request.headers))
        if request.url.path.endswith("/ask/stream"):
            body = b'data: {"event":"token","text":"12 ngay"}\n\ndata: [DONE]\n\n'
            return httpx.Response(200, content=body, headers={"Content-Type": "text/event-stream"})
        return httpx.Response(
            200,
            json={"status": "verified", "answer": "12 ngày phép.", "verification_ratio": 1.0, "verified_claims": []},
        )

    client = TrustworthyRagClient(
        base_url="http://127.0.0.1:8000",
        api_key="rag_live_demo",
        http_client=httpx.Client(transport=httpx.MockTransport(_handler)),
    )
    res = client.ask("Phép năm?", idempotency_key="idem-sdk-1", traceparent=tp)
    assert res.status == "verified"
    assert seen_headers["traceparent"] == tp
    assert seen_headers["idempotency-key"] == "idem-sdk-1"
    assert seen_headers["x-api-key"] == "rag_live_demo"

    events = list(client.ask_stream("Phép năm?"))
    assert events == [{"event": "token", "text": "12 ngay"}]

    ts_sdk = (ROOT / "sdk" / "typescript" / "index.ts").read_text(encoding="utf-8")
    assert "traceparent" in ts_sdk and "Idempotency-Key" in ts_sdk


def test_hardened_dockerfile_slsa_ci_helm_pss_restricted_and_airgapped_bundle():
    df = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "USER 10001:10001" in df
    assert "TIKTOKEN_CACHE_DIR=/app/.tiktoken_cache" in df

    ci_raw = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "id-token: write" in ci_raw
    for job_name in ("sast-and-secrets:", "test-and-migrations:", "ai-eval-and-redteam-gate:", "supply-chain-sbom-and-sign:"):
        assert job_name in ci_raw
    assert "cyclonedx-json" in ci_raw
    assert "cosign-installer" in ci_raw
    assert ".trivyignore" not in ci_raw

    helm_raw = (ROOT / "deploy" / "helm" / "trustworthy-rag" / "values.yaml").read_text(encoding="utf-8")
    assert "runAsNonRoot: true" in helm_raw
    assert "runAsUser: 10001" in helm_raw
    assert "readOnlyRootFilesystem: true" in helm_raw
    assert "allowPrivilegeEscalation: false" in helm_raw
    assert "- ALL" in helm_raw
    assert "poolMode: transaction" in helm_raw

    netpol = (ROOT / "deploy" / "helm" / "trustworthy-rag" / "templates" / "networkpolicy.yaml").read_text(encoding="utf-8")
    assert "trustworthy-rag-default-deny" in netpol
    assert "6432" in netpol

    hpa = (ROOT / "deploy" / "helm" / "trustworthy-rag" / "templates" / "hpa-celery.yaml").read_text(encoding="utf-8")
    assert "HorizontalPodAutoscaler" in hpa

    airgap = (ROOT / "deploy" / "airgapped" / "AIRGAPPED_ODC_BUNDLE.md").read_text(encoding="utf-8")
    assert "PaddleOCR-VL-1.6" in airgap and "TIKTOKEN_CACHE_DIR" in airgap


def test_rfc7807_problem_details_idempotency_echo_and_150_multilingual_golden_set():
    import json
    from fastapi.testclient import TestClient
    from main import app

    client = TestClient(app)
    res = client.post(
        "/api/v1/rag/ask",
        headers={"Idempotency-Key": "idem-rfc7807-check"},
        json={"question": ""},
    )
    assert res.status_code == 422
    assert res.headers.get("Idempotency-Key") == "idem-rfc7807-check"
    body = res.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert body["status"] == 422
    assert body["title"] == "Validation Error"
    assert body["instance"] == "/api/v1/rag/ask"

    golden_150 = json.loads((ROOT / "data" / "eval" / "multilingual_golden_150.json").read_text(encoding="utf-8"))
    assert len(golden_150) == 150
    langs = {item.get("language") for item in golden_150 if "language" in item}
    assert {"vi", "en", "ja"}.issubset(langs)


def test_grafana_dashboard_metrics_match_prometheus_endpoint():
    import json
    import re
    from fastapi.testclient import TestClient
    from app.observability.tracing import rag_tracer
    from main import app

    tid = rag_tracer.new_trace_id()
    with rag_tracer.start_span(trace_id=tid, name="retrieval", tenant_id="t-prom"):
        pass
    with rag_tracer.start_span(trace_id=tid, name="llm_generation", tenant_id="t-prom"):
        pass

    client = TestClient(app)
    prom_res = client.get("/metrics/prometheus")
    assert prom_res.status_code == 200
    prom_text = prom_res.text

    dash = json.loads((ROOT / "docker" / "observability" / "grafana_rag_dashboard.json").read_text(encoding="utf-8"))
    for panel in dash["panels"]:
        for target in panel.get("targets", []):
            expr = target["expr"]
            metric_name = re.split(r"[{(\s]", expr, maxsplit=1)[0]
            assert metric_name in prom_text, f"Grafana panel '{panel['title']}' metric '{metric_name}' missing from /metrics/prometheus"
