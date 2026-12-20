"""API tests for end-to-end POST /api/v1/rag/ask (retrieval -> LLM claims -> citation verification)."""

from dataclasses import replace
import json
import re

from fastapi.testclient import TestClient
import pytest

from app.ai.ollama_client import OllamaClientError
from app.core.config import settings
from app.core.security import create_access_token
from app.rag.service import get_llm
from main import create_app

TEST_SECRET = "test-only-super-secret-key-at-least-32-chars!"
REAL_QUOTE = "được hưởng 12 ngày nghỉ phép có lương mỗi năm"
_BLOCK_RE = re.compile(r"\[EVIDENCE_ID=(?P<eid>[^|\]]+?) \|[^\]]*\]\n(?P<body>.*?)(?=\n\n\[EVIDENCE_ID=|\n\nRespond strictly)", re.S)


class _QuotingLLM:
    """Fake LLM: cites the evidence block that truly contains REAL_QUOTE and adds one hallucinated claim."""

    def __init__(self) -> None:
        self.calls = 0

    def generate(self, prompt: str, *, system: str | None = None, temperature: float = 0.1, json_mode: bool = False) -> str:
        self.calls += 1
        evidence_id = next(
            (m.group("eid") for m in _BLOCK_RE.finditer(prompt) if REAL_QUOTE in m.group("body")),
            "missing",
        )
        return json.dumps(
            {
                "claims": [
                    {"statement": "Nhân sự chính thức có 12 ngày phép năm có lương.", "evidence_id": evidence_id, "quote": REAL_QUOTE},
                    {"statement": "Nhân sự được nghỉ 30 ngày phép.", "evidence_id": evidence_id, "quote": "được nghỉ 30 ngày phép"},
                ]
            },
            ensure_ascii=False,
        )


class _DownLLM:
    def generate(self, prompt: str, **_kwargs: object) -> str:
        raise OllamaClientError("connection refused")


class _GarbageLLM:
    def generate(self, prompt: str, **_kwargs: object) -> str:
        return "Xin chào, đây không phải JSON."


def _client_with_llm(llm: object) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_llm] = lambda: llm
    return TestClient(app)


def test_ask_returns_only_verified_claims_with_exact_positions() -> None:
    llm = _QuotingLLM()
    client = _client_with_llm(llm)

    response = client.post("/api/v1/rag/ask", json={"question": "Nhân sự chính thức được bao nhiêu ngày nghỉ phép năm?"})

    assert response.status_code == 200
    body = response.json()
    assert llm.calls == 1
    assert body["status"] == "partially_verified"
    assert body["verification_ratio"] == 0.5
    assert body["retrieved_evidence"][0]["source_file"] == "02_chinh_sach_nghi_phep.txt"

    verified = body["verified_claims"][0]
    assert verified["source_file"] == "02_chinh_sach_nghi_phep.txt"
    assert verified["end_position"] - verified["start_position"] == len(REAL_QUOTE)
    assert body["rejected_claims"][0]["reason"] == "quote_not_found_in_source_chunk"
    assert "30 ngày" not in body["answer"]


def test_ask_abstains_without_calling_llm_when_no_evidence() -> None:
    llm = _QuotingLLM()
    client = _client_with_llm(llm)

    response = client.post(
        "/api/v1/rag/ask",
        json={"question": "Cổ tức quý IV năm 2026 của ABC Corporation trên sàn chứng khoán là bao nhiêu phần trăm?"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "insufficient_evidence"
    assert body["retrieved_evidence"] == []
    assert llm.calls == 0


def test_ask_maps_llm_failures_to_503_and_502() -> None:
    question = {"question": "Nhân sự chính thức được bao nhiêu ngày nghỉ phép năm?"}

    down = _client_with_llm(_DownLLM()).post("/api/v1/rag/ask", json=question)
    assert down.status_code == 503
    assert down.json()["error_code"] == "LLM_UNAVAILABLE"
    assert "connection refused" not in down.text

    garbage = _client_with_llm(_GarbageLLM()).post("/api/v1/rag/ask", json=question)
    assert garbage.status_code == 502
    assert garbage.json()["error_code"] == "LLM_OUTPUT_INVALID"


def test_ask_rejects_blank_question_and_invalid_top_k() -> None:
    client = _client_with_llm(_QuotingLLM())
    assert client.post("/api/v1/rag/ask", json={"question": "   "}).status_code == 422
    assert client.post("/api/v1/rag/ask", json={"question": "nghỉ phép", "top_k": 0}).status_code == 422


def test_ask_requires_jwt_and_isolates_tenants_when_auth_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    secured = replace(settings, auth_enabled=True, jwt_secret_key=TEST_SECRET)
    monkeypatch.setattr("app.rag.service.settings", secured)
    monkeypatch.setattr("app.core.security.settings", secured)
    llm = _QuotingLLM()
    client = _client_with_llm(llm)
    question = {"question": "Nhân sự chính thức được bao nhiêu ngày nghỉ phép năm?"}

    assert client.post("/api/v1/rag/ask", json=question).status_code == 401

    outsider = create_access_token(user_id="x1", tenant_id="tenant-other", role="admin", secret_key=TEST_SECRET)
    resp = client.post("/api/v1/rag/ask", json=question, headers={"Authorization": f"Bearer {outsider}"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "insufficient_evidence"
    assert resp.json()["retrieved_evidence"] == []
    assert llm.calls == 0

    member = create_access_token(user_id="v1", tenant_id="tenant-abc-demo", role="viewer", secret_key=TEST_SECRET)
    ok = client.post("/api/v1/rag/ask", json=question, headers={"Authorization": f"Bearer {member}"})
    assert ok.status_code == 200
    assert len(ok.json()["verified_claims"]) == 1
