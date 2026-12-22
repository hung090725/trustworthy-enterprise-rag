"""Adapter for OpenAI-compatible inference servers and gateways.

Works with services exposing POST /embeddings and POST /chat/completions,
including compatible self-hosted gateways. Provider-specific extensions are
intentionally kept outside the RAG orchestration layer.
"""

from collections.abc import Callable, Sequence
import random
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app.ai.ollama_client import AIProviderError
from app.core.config import settings

_RETRYABLE_STATUS_CODES = frozenset({408, 425, 429, 500, 502, 503, 504})

FPT_TOKEN_FACTORY_DEFAULT_BASE_URL = "https://mkp-api.fptcloud.com/v1"
FPT_TOKEN_FACTORY_DEFAULT_LLM_MODEL = "DeepSeek-R1"
FPT_TOKEN_FACTORY_DEFAULT_EMBEDDING_MODEL = "Vietnamese_Embedding"
FPT_TOKEN_FACTORY_DEFAULT_RERANK_MODEL = "BAAI/bge-reranker-v2-m3"


class OpenAICompatibleClientError(AIProviderError):
    """Sanitized adapter error that never includes credentials or raw provider bodies."""


class OpenAICompatibleClient:
    """Implements both embedding and generation protocols over OpenAI-compatible HTTP APIs."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        api_key: str | None = None,
        embedding_model: str | None = None,
        llm_model: str | None = None,
        expected_dimension: int | None = None,
        timeout_seconds: float = 45.0,
        max_retries: int | None = None,
        retry_base_delay: float | None = None,
        http_client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
        random_fn: Callable[[], float] = random.random,
    ) -> None:
        self.base_url = (base_url if base_url is not None else settings.openai_compatible_base_url).strip().rstrip("/")
        parsed = urlparse(self.base_url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("OPENAI_COMPAT_BASE_URL must be an absolute HTTP(S) URL.")
        self._api_key = (api_key if api_key is not None else settings.openai_compatible_api_key).strip()
        self.embedding_model = embedding_model or settings.openai_compatible_embedding_model
        self.llm_model = llm_model or settings.openai_compatible_llm_model
        self.expected_dimension = (
            expected_dimension if expected_dimension is not None else settings.embedding_dimension
        )
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries if max_retries is not None else settings.openai_compatible_max_retries
        self.retry_base_delay = (
            retry_base_delay
            if retry_base_delay is not None
            else settings.openai_compatible_retry_base_delay
        )
        if self.timeout_seconds <= 0 or self.max_retries < 0 or self.retry_base_delay < 0:
            raise ValueError("Timeout must be > 0 and retry settings must be >= 0.")
        self._external_client = http_client
        self.sleep_fn = sleep_fn
        self.random_fn = random_fn
        self._client = http_client or httpx.Client(
            timeout=httpx.Timeout(self.timeout_seconds),
            limits=httpx.Limits(max_connections=100, max_keepalive_connections=20),
            trust_env=False,
        )

    def __repr__(self) -> str:
        return (
            "OpenAICompatibleClient("
            f"base_url={self.base_url!r}, llm_model={self.llm_model!r}, "
            f"embedding_model={self.embedding_model!r}, "
            f"expected_dimension={self.expected_dimension}, "
            f"api_key_configured={bool(self._api_key)})"
        )

    def close(self) -> None:
        """Close the pooled HTTP connection when the application shuts down."""
        if self._external_client is None:
            self._client.close()

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        return headers

    def _post(self, path: str, payload: dict[str, object]) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        for attempt in range(self.max_retries + 1):
            try:
                response = self._client.post(url, json=payload, headers=self._headers())
                if response.status_code in _RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    retry_after = response.headers.get("Retry-After", "").strip()
                    try:
                        delay = min(30.0, max(0.0, float(retry_after))) if retry_after else None
                    except ValueError:
                        delay = None
                    if delay is None:
                        delay = self.retry_base_delay * (2**attempt) + self.random_fn() * 0.15
                    self.sleep_fn(delay)
                    continue
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise OpenAICompatibleClientError("Provider returned an unexpected JSON response.")
                return data
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else "unknown"
                raise OpenAICompatibleClientError(
                    f"OpenAI-compatible request to {path} failed (HTTP {status})."
                ) from None
            except httpx.HTTPError as exc:
                if attempt < self.max_retries:
                    self.sleep_fn(self.retry_base_delay * (2**attempt) + self.random_fn() * 0.15)
                    continue
                raise OpenAICompatibleClientError(
                    f"OpenAI-compatible request to {path} failed ({type(exc).__name__})."
                ) from None
            except ValueError:
                raise OpenAICompatibleClientError(
                    f"Provider returned invalid JSON from {path}."
                ) from None
        raise OpenAICompatibleClientError(f"OpenAI-compatible request to {path} exhausted retries.")

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        items = [str(item) for item in texts]
        if not items:
            return []
        data = self._post(
            "/embeddings",
            {"model": self.embedding_model, "input": items},
        )
        records = data.get("data")
        if not isinstance(records, list) or len(records) != len(items):
            raise OpenAICompatibleClientError("Embedding endpoint returned an unexpected data list.")
        if all(isinstance(item, dict) and isinstance(item.get("index"), int) for item in records):
            records = sorted(records, key=lambda item: item["index"])
        vectors: list[list[float]] = []
        for idx, item in enumerate(records):
            vector = item.get("embedding") if isinstance(item, dict) else None
            if not isinstance(vector, list) or not vector or not all(
                isinstance(value, (int, float)) and not isinstance(value, bool) for value in vector
            ):
                raise OpenAICompatibleClientError(f"Embedding at index {idx} is invalid.")
            if self.expected_dimension > 0 and len(vector) != self.expected_dimension:
                raise OpenAICompatibleClientError(
                    f"Embedding dimension mismatch at index {idx}: "
                    f"expected {self.expected_dimension}, got {len(vector)}."
                )
            vectors.append([float(value) for value in vector])
        return vectors

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> str:
        if not prompt.strip():
            raise ValueError("Prompt must not be empty.")
        messages: list[dict[str, str]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, object] = {
            "model": self.llm_model,
            "messages": messages,
            "temperature": temperature,
            "stream": False,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        data = self._post("/chat/completions", payload)
        choices = data.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise OpenAICompatibleClientError("Chat endpoint returned no choices.")
        message = choices[0].get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str):
            raise OpenAICompatibleClientError("Chat endpoint returned no text content.")
        return content

    def rerank(
        self,
        query: str,
        documents: Sequence[str],
        *,
        model: str | None = None,
        top_n: int | None = None,
    ) -> list[dict[str, float | int]]:
        """Call OpenAI/Jina/FPT Token Factory compatible POST /rerank endpoint.

        Returns a list of ``{"index": int, "relevance_score": float}`` sorted by
        descending relevance score.
        """
        if not query.strip():
            raise ValueError("Query must not be empty.")
        docs = [str(doc) for doc in documents]
        if not docs:
            return []
        payload: dict[str, object] = {
            "model": model or FPT_TOKEN_FACTORY_DEFAULT_RERANK_MODEL,
            "query": query,
            "documents": docs,
        }
        if top_n is not None and top_n > 0:
            payload["top_n"] = min(int(top_n), len(docs))
        data = self._post("/rerank", payload)
        results = data.get("results") or data.get("data")
        if not isinstance(results, list):
            raise OpenAICompatibleClientError("Rerank endpoint returned an unexpected results list.")
        parsed: list[dict[str, float | int]] = []
        for item in results:
            if not isinstance(item, dict):
                continue
            idx = item.get("index")
            score = item.get("relevance_score", item.get("score"))
            if isinstance(idx, int) and isinstance(score, (int, float)) and not isinstance(score, bool):
                parsed.append({"index": idx, "relevance_score": float(score)})
        parsed.sort(key=lambda r: float(r["relevance_score"]), reverse=True)
        return parsed


def create_fpt_token_factory_client(
    *,
    api_key: str | None = None,
    base_url: str = FPT_TOKEN_FACTORY_DEFAULT_BASE_URL,
    llm_model: str = FPT_TOKEN_FACTORY_DEFAULT_LLM_MODEL,
    embedding_model: str = FPT_TOKEN_FACTORY_DEFAULT_EMBEDDING_MODEL,
    expected_dimension: int | None = None,
    http_client: httpx.Client | None = None,
) -> OpenAICompatibleClient:
    """Create a pre-configured OpenAI-compatible client for FPT AI Factory / Token Factory.

    For strict Offline ODC environments where no external network is allowed,
    switch ``AI_PROVIDER=ollama`` with ``OLLAMA_LLM_MODEL=qwen3.5:4b`` (or ``qwen3.5:9b``).
    """
    return OpenAICompatibleClient(
        base_url=base_url,
        api_key=api_key,
        llm_model=llm_model,
        embedding_model=embedding_model,
        expected_dimension=expected_dimension,
        http_client=http_client,
    )
