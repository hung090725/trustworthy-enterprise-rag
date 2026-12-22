"""Phase 11 (Observability & Reliability) and Phase 12 (Enterprise UI & Admin APIs) tests."""

from dataclasses import replace
import json
import logging

from fastapi.testclient import TestClient
import pytest

from app.core.config import settings
from app.core.logging_config import PiiRedactingJsonFormatter
from app.core.metrics import MetricsCollector
from app.core.resilience import CircuitBreaker, CircuitOpenError
from app.core.security import create_access_token
from main import app

_TEST_SECRET = "phase11-12-jwt-secret-key-at-least-32-chars!"


class TestPhase11ObservabilityAndReliability:
    """Tests for Circuit Breaker, MetricsCollector, Correlation ID, and Safe Logging."""

    def test_circuit_breaker_opens_and_recovers(self) -> None:
        now = [100.0]
        cb = CircuitBreaker("test-llm", failure_threshold=2, recovery_timeout_seconds=15.0, clock_fn=lambda: now[0])

        def _fail():
            raise RuntimeError("upstream down")

        with pytest.raises(RuntimeError):
            cb.call(_fail)
        with pytest.raises(RuntimeError):
            cb.call(_fail)
        assert cb.snapshot().state == "OPEN"

        # Immediately fails fast without calling dependency
        with pytest.raises(CircuitOpenError):
            cb.call(lambda: "should-not-run")

        # After recovery timeout -> HALF_OPEN -> CLOSED on success
        now[0] += 16.0
        assert cb.call(lambda: "ok") == "ok"
        assert cb.snapshot().state == "CLOSED"

    def test_structured_logger_scrubs_passwords_jwts_and_pii(self) -> None:
        formatter = PiiRedactingJsonFormatter()
        jwt_sample = "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJ1MSJ9.signaturepart12345"
        record = logging.LogRecord(
            name="app.auth",
            level=logging.WARNING,
            pathname=__file__,
            lineno=1,
            msg=f"password=MySecret123! token={jwt_sample} phone=0912345678",
            args=(),
            exc_info=None,
        )
        record.request_id = "req-1"
        record.correlation_id = "corr-1"
        out = json.loads(formatter.format(record))
        assert out["request_id"] == "req-1"
        assert out["correlation_id"] == "corr-1"
        assert "MySecret123!" not in out["message"]
        assert jwt_sample not in out["message"]
        assert "0912345678" not in out["message"]
        assert "[REDACTED_JWT]" in out["message"]

    def test_metrics_collector_tracks_db_embedding_llm_jobs_and_errors(self) -> None:
        m = MetricsCollector()
        m.record_http(500, 12.5)
        m.record_error_code("INTERNAL_SERVER_ERROR")
        m.record_db(4.2)
        m.record_embedding(15.0, retries=1)
        m.record_llm(42.0)
        m.record_job(completed=True)
        m.record_rag_outcome("verified")
        snap = m.snapshot()
        assert snap["http"]["error_responses"] == 1
        assert snap["http"]["error_codes"]["INTERNAL_SERVER_ERROR"] == 1
        assert snap["database"]["queries_total"] == 1
        assert snap["embedding"]["retries_total"] == 1
        assert snap["llm"]["calls_total"] == 1
        assert snap["jobs"]["completed_total"] == 1
        assert snap["rag"]["verified"] == 1

    def test_correlation_id_and_request_id_headers_returned(self) -> None:
        client = TestClient(app)
        resp = client.get("/health", headers={"X-Request-ID": "req-abc", "X-Correlation-ID": "corr-xyz"})
        assert resp.status_code == 200
        assert resp.headers["X-Request-ID"] == "req-abc"
        assert resp.headers["X-Correlation-ID"] == "corr-xyz"


class TestPhase12EnterprisePortalAndBackendSecurity:
    """Tests for Portal UI HTML and permission-aware Admin APIs."""

    def test_portal_ui_contains_all_enterprise_sections(self) -> None:
        client = TestClient(app)
        root_resp = client.get("/")
        assert root_resp.status_code == 200
        assert "/static/shadcn/" in root_resp.text

        resp = client.get("/legacy")
        assert resp.status_code == 200
        html = resp.text
        for section in (
            "AI Chat",
            "Citation Viewer",
            "Document Management",
            "Upload Document",
            "Ingestion Status",
            "Document Detail",
            "Evaluation Dashboard",
            "User Management",
            "Audit Logs",
            "System Settings",
        ):
            assert section in html

    def test_admin_endpoints_enforce_backend_rbac(self, monkeypatch: pytest.MonkeyPatch) -> None:
        secured = replace(settings, auth_enabled=True, jwt_secret_key=_TEST_SECRET)
        monkeypatch.setattr("app.core.security.settings", secured)
        monkeypatch.setattr("app.rag.service.settings", secured)
        monkeypatch.setattr("app.api.admin_routes.settings", secured)

        client = TestClient(app)
        viewer_tok = create_access_token(user_id="u1", tenant_id="t1", role="viewer")
        admin_tok = create_access_token(user_id="a1", tenant_id="t1", role="org_admin")

        # Viewer blocked from users, audit logs, and system settings at backend
        assert client.get("/api/v1/admin/users", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403
        assert client.get("/api/v1/admin/audit-logs", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403
        assert client.get("/api/v1/admin/settings", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 403

        # Org admin allowed and settings never expose secrets
        r_set = client.get("/api/v1/admin/settings", headers={"Authorization": f"Bearer {admin_tok}"})
        assert r_set.status_code == 200
        body = r_set.json()
        assert "jwt_secret_key" not in body
        assert "gemini_api_key" not in body
        assert "database_url" not in body

        # Roles & Documents list work cleanly
        assert client.get("/api/v1/admin/roles").status_code == 200
        r_docs = client.get("/api/v1/admin/documents?q=01&page=1&page_size=5", headers={"Authorization": f"Bearer {viewer_tok}"})
        assert r_docs.status_code == 200
