"""Official Python SDK for Trustworthy Enterprise RAG Platform (OpenAPI 3.1 aligned).

Supports:
- Automatic W3C `traceparent` propagation
- `Idempotency-Key` generation for state-mutating calls
- Exponential backoff retries on 429/502/503/504
- Synchronous & Async Streaming SSE (`ask_stream`)
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
import json
import secrets
import time
from typing import Any

import httpx


def generate_traceparent() -> str:
    return f"00-{secrets.token_hex(16)}-{secrets.token_hex(8)}-01"


@dataclass(frozen=True)
class RagAskResponse:
    status: str
    answer: str
    verification_ratio: float
    verified_claims: list[dict[str, Any]]
    raw: dict[str, Any]


class TrustworthyRagClient:
    """Typed Enterprise RAG Python SDK with W3C TraceContext, Idempotency-Key, and Backoff Retries."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        *,
        api_key: str = "",
        bearer_token: str = "",
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key.strip()
        self.bearer_token = bearer_token.strip()
        self.max_retries = max(0, int(max_retries))
        self._external_client = http_client
        self._client = http_client or httpx.Client(timeout=timeout_seconds, trust_env=False)

    def close(self) -> None:
        if self._external_client is None:
            self._client.close()

    @property
    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.api_key:
            headers["X-API-Key"] = self.api_key
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        return headers

    def _build_headers(self, *, idempotency_key: str | None = None, traceparent: str | None = None) -> dict[str, str]:
        headers = self._headers
        headers["traceparent"] = traceparent or generate_traceparent()
        headers["Idempotency-Key"] = idempotency_key or secrets.token_hex(16)
        return headers

    def _request_with_retry(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
        traceparent: str | None = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = self._build_headers(idempotency_key=idempotency_key, traceparent=traceparent)
        for attempt in range(self.max_retries + 1):
            resp = self._client.request(method, url, json=json_body, headers=headers)
            if resp.status_code in {429, 502, 503, 504} and attempt < self.max_retries:
                time.sleep(0.25 * (2**attempt))
                continue
            resp.raise_for_status()
            return resp.json()
        raise RuntimeError("Request retries exhausted.")  # pragma: no cover

    def ask(
        self,
        question: str,
        *,
        top_k: int = 5,
        use_db: bool = False,
        tenant_slug: str = "abc-corp",
        idempotency_key: str | None = None,
        traceparent: str | None = None,
    ) -> RagAskResponse:
        data = self._request_with_retry(
            "POST",
            "/api/v1/rag/ask",
            json_body={
                "question": question,
                "top_k": top_k,
                "use_db": use_db,
                "tenant_slug": tenant_slug,
            },
            idempotency_key=idempotency_key,
            traceparent=traceparent,
        )
        return RagAskResponse(
            status=str(data.get("status", "")),
            answer=str(data.get("answer", "")),
            verification_ratio=float(data.get("verification_ratio", 0.0)),
            verified_claims=list(data.get("verified_claims", [])),
            raw=data,
        )

    def ask_stream(
        self,
        question: str,
        *,
        top_k: int = 5,
        use_db: bool = False,
        tenant_slug: str = "abc-corp",
        traceparent: str | None = None,
    ) -> Iterator[dict[str, Any]]:
        """Stream SSE events from /api/v1/rag/ask/stream."""
        url = f"{self.base_url}/api/v1/rag/ask/stream"
        headers = self._build_headers(traceparent=traceparent)
        headers["Accept"] = "text/event-stream"
        with self._client.stream(
            "POST",
            url,
            json={"question": question, "top_k": top_k, "use_db": use_db, "tenant_slug": tenant_slug},
            headers=headers,
        ) as resp:
            resp.raise_for_status()
            for line in resp.iter_lines():
                if line.startswith("data: "):
                    payload = line[6:].strip()
                    if payload and payload != "[DONE]":
                        yield json.loads(payload)
