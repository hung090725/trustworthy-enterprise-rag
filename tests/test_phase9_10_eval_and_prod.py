"""Phase 9 & 10 tests: Evaluation Regression Gate, Eval API, PII-safe JSON Logging, and Production Hygiene."""

import json
import logging

from fastapi.testclient import TestClient

from app.core.logging_config import PiiRedactingJsonFormatter
from app.evaluation.regression import RegressionThresholds, run_regression_suite
from main import app
from scripts.verify_production_readiness import check_repo_hygiene


def test_regression_suite_passes_quality_gate() -> None:
    summary = run_regression_suite(
        thresholds=RegressionThresholds(min_recall_at_k=0.70, min_mrr=0.70, min_abstention_accuracy=0.80)
    )
    assert summary.total_cases == 10
    assert summary.passed_gate is True
    assert summary.mean_recall_at_k >= 0.70
    assert summary.abstention_accuracy >= 0.80


def test_eval_summary_api_endpoint() -> None:
    client = TestClient(app)
    resp = client.get("/api/v1/rag/eval/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert body["passed_gate"] is True
    assert body["total_cases"] == 10


def test_pii_redacting_json_logger_scrubs_secrets_and_pii() -> None:
    formatter = PiiRedactingJsonFormatter()
    record = logging.LogRecord(
        name="rag.audit",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="User 0912345678 used AIzaSyD1234567890123456789012345678",
        args=(),
        exc_info=None,
    )
    record.request_id = "req-123"
    parsed = json.loads(formatter.format(record))
    assert parsed["request_id"] == "req-123"
    assert "0912345678" not in parsed["message"]
    assert "AIzaSyD" not in parsed["message"]
    assert "[REDACTED_PHONE]" in parsed["message"]
    assert "[REDACTED_API_KEY]" in parsed["message"]


def test_production_repo_hygiene_has_zero_errors() -> None:
    assert check_repo_hygiene() == []
