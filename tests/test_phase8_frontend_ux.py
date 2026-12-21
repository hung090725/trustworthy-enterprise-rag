"""Phase 8 Frontend & Product UX verification tests."""

from fastapi.testclient import TestClient

from main import app


def test_portal_ui_has_xss_escaping_aria_tabs_retry_and_eval_auth_headers() -> None:
    client = TestClient(app)
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.text

    assert "function escapeHtml(" in html
    assert 'role="tablist"' in html
    assert 'role="tab"' in html
    assert "renderErrorWithRetry(" in html
    assert "recordFeedback(" in html
    assert 'fetch("/api/v1/rag/eval/summary", { headers: authHeaders() })' in html
    assert 'fetch("/api/v1/rag/eval/history", { headers: authHeaders() })' in html
