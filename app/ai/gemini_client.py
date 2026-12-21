"""Google Gemini Free API adapter (google-genai SDK) with fixed 768d embeddings and 429 backoff."""

from collections.abc import Callable, Sequence
import random
import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
import httpx

from app.ai.ollama_client import AIProviderError
from app.core.config import settings

_RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 500, 502, 503, 504})

_CLAIMS_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "claims": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "statement": {"type": "string"},
                    "evidence_id": {"type": "string"},
                    "quote": {"type": "string"},
                },
                "required": ["statement", "evidence_id", "quote"],
            },
        }
    },
    "required": ["claims"],
}


class GeminiClientError(AIProviderError):
    """Raised when Gemini API calls fail or return unexpected data (never exposes API keys)."""


class GeminiClient:
    """Enterprise Gemini adapter implementing EmbeddingProvider and LLMProvider protocols."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        embedding_model: str | None = None,
        llm_model: str | None = None,
        expected_dimension: int | None = None,
        max_retries: int | None = None,
        base_delay_seconds: float | None = None,
        sdk_client: Any | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._api_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
        self.embedding_model = embedding_model or settings.gemini_embedding_model
        self.llm_model = llm_model or settings.gemini_llm_model
        self.expected_dimension = (
            expected_dimension if expected_dimension is not None else settings.embedding_dimension
        )
        self.max_retries = max_retries if max_retries is not None else settings.gemini_max_retries
        self.base_delay_seconds = (
            base_delay_seconds if base_delay_seconds is not None else settings.gemini_retry_base_delay
        )
        self._sdk_client = sdk_client
        self._sleep_fn = sleep_fn

    def __repr__(self) -> str:
        # Never reveal API key in repr or debug logs.
        has_key = bool(self._api_key)
        return (
            f"GeminiClient(llm_model={self.llm_model!r}, "
            f"embedding_model={self.embedding_model!r}, "
            f"expected_dimension={self.expected_dimension}, api_key_configured={has_key})"
        )

    def _get_client(self) -> Any:
        if self._sdk_client is not None:
            return self._sdk_client
        if not self._api_key:
            raise GeminiClientError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in local .env (never commit it)."
            )
        self._sdk_client = genai.Client(
            api_key=self._api_key,
            http_options={"timeout": 30_000},
        )
        return self._sdk_client

    def _call_with_retry(self, operation_name: str, fn: Callable[[], Any]) -> Any:
        attempt = 0
        while True:
            try:
                return fn()
            except genai_errors.APIError as exc:
                status_code = getattr(exc, "code", None)
                if status_code in _RETRYABLE_STATUS_CODES and attempt < self.max_retries:
                    delay = self.base_delay_seconds * (2**attempt) + random.uniform(0.0, 0.2)
                    attempt += 1
                    if delay > 0:
                        self._sleep_fn(delay)
                    continue
                raise GeminiClientError(
                    f"Gemini {operation_name} failed (status={status_code or 'unknown'})."
                ) from None
            except (httpx.HTTPError, TimeoutError) as exc:
                if attempt < self.max_retries:
                    delay = self.base_delay_seconds * (2**attempt)
                    attempt += 1
                    if delay > 0:
                        self._sleep_fn(delay)
                    continue
                raise GeminiClientError(
                    f"Gemini {operation_name} transport failed ({type(exc).__name__})."
                ) from None

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Embed texts at fixed expected_dimension (default 768) via gemini-embedding-001."""
        items = [text for text in texts]
        if not items:
            return []

        client = self._get_client()
        config = types.EmbedContentConfig(output_dimensionality=self.expected_dimension)

        response = self._call_with_retry(
            "embed_content",
            lambda: client.models.embed_content(
                model=self.embedding_model,
                contents=items,
                config=config,
            ),
        )

        raw_embeddings = getattr(response, "embeddings", None)
        if not isinstance(raw_embeddings, list) or len(raw_embeddings) != len(items):
            raise GeminiClientError("Gemini embed_content returned an unexpected embeddings list.")

        vectors: list[list[float]] = []
        for idx, emb_obj in enumerate(raw_embeddings):
            values = getattr(emb_obj, "values", None)
            if not isinstance(values, list) or not values:
                raise GeminiClientError(f"Gemini embedding at index {idx} is empty or invalid.")
            if self.expected_dimension > 0 and len(values) != self.expected_dimension:
                raise GeminiClientError(
                    f"Gemini embedding dimension mismatch at index {idx}: "
                    f"expected {self.expected_dimension}, got {len(values)}."
                )
            vectors.append([float(v) for v in values])
        return vectors

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> str:
        """Generate grounded output via Gemini Interactions API (store=False for data privacy)."""
        del temperature  # Gemini 4 ignores custom temperature and warns if supplied.
        if not prompt.strip():
            raise ValueError("Prompt must not be empty.")

        client = self._get_client()
        kwargs: dict[str, Any] = {
            "model": self.llm_model,
            "input": prompt,
            "store": False,
        }
        if system:
            kwargs["system_instruction"] = system
        if json_mode:
            kwargs["response_format"] = {
                "type": "text",
                "mime_type": "application/json",
                "schema": _CLAIMS_JSON_SCHEMA,
            }

        interaction = self._call_with_retry(
            "interactions.create",
            lambda: client.interactions.create(**kwargs),
        )
        output = getattr(interaction, "output_text", None)
        if not isinstance(output, str):
            raise GeminiClientError("Gemini interaction response missing 'output_text'.")
        return output
