"""Local Ollama HTTP client for embeddings and grounded text generation."""

from collections.abc import Callable, Sequence
import time
from typing import Protocol

import httpx

from app.core.config import settings


class AIProviderError(RuntimeError):
    """Base runtime error for any configured embedding or LLM provider."""


class OllamaClientError(AIProviderError):
    """Raised when communicating with or parsing responses from Ollama fails."""


class EmbeddingProvider(Protocol):
    """Interface for text embedding providers."""

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one embedding vector per input string."""


class LLMProvider(Protocol):
    """Interface for local or remote text generation providers."""

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> str:
        """Generate a completion string for the supplied prompt."""


class OllamaClient:
    """Thin, testable HTTP client for a local Ollama server (no API key required)."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        embedding_model: str | None = None,
        llm_model: str | None = None,
        expected_dimension: int | None = None,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        retry_base_delay: float = 0.5,
        http_client: httpx.Client | None = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.base_url = (base_url or settings.ollama_base_url).rstrip("/")
        self.embedding_model = embedding_model or settings.ollama_embedding_model
        self.llm_model = llm_model or settings.ollama_llm_model
        self.expected_dimension = expected_dimension if expected_dimension is not None else settings.embedding_dimension
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self.retry_base_delay = retry_base_delay
        self._external_client = http_client
        self._sleep_fn = sleep_fn

    def _post_json(self, path: str, payload: dict[str, object]) -> dict[str, object]:
        url = f"{self.base_url}{path}"
        attempt = 0
        while True:
            try:
                if self._external_client is not None:
                    response = self._external_client.post(url, json=payload, timeout=self.timeout_seconds)
                else:
                    with httpx.Client(timeout=self.timeout_seconds, trust_env=False) as client:
                        response = client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                break
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code if exc.response is not None else 0
                if status in {429, 500, 502, 503, 504} and attempt < self.max_retries:
                    delay = self.retry_base_delay * (2**attempt)
                    attempt += 1
                    if delay > 0:
                        self._sleep_fn(delay)
                    continue
                raise OllamaClientError(f"Ollama request to {path} failed (HTTPStatusError).") from exc
            except httpx.HTTPError as exc:
                if attempt < self.max_retries:
                    delay = self.retry_base_delay * (2**attempt)
                    attempt += 1
                    if delay > 0:
                        self._sleep_fn(delay)
                    continue
                raise OllamaClientError(f"Ollama request to {path} failed ({type(exc).__name__}).") from exc
            except ValueError as exc:
                raise OllamaClientError(f"Ollama returned invalid JSON from {path}.") from exc

        if not isinstance(data, dict):
            raise OllamaClientError(f"Ollama returned unexpected response type from {path}.")
        return data

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Generate embeddings via Ollama /api/embed and validate vector dimensions."""
        items = [text for text in texts]
        if not items:
            return []

        data = self._post_json(
            "/api/embed",
            {"model": self.embedding_model, "input": items},
        )
        embeddings = data.get("embeddings")
        if not isinstance(embeddings, list) or len(embeddings) != len(items):
            raise OllamaClientError("Ollama /api/embed returned an unexpected number of embeddings.")

        result: list[list[float]] = []
        for idx, vector in enumerate(embeddings):
            if not isinstance(vector, list) or not all(isinstance(v, (int, float)) for v in vector):
                raise OllamaClientError(f"Embedding at index {idx} is not a numeric vector.")
            if self.expected_dimension > 0 and len(vector) != self.expected_dimension:
                raise OllamaClientError(
                    f"Embedding dimension mismatch at index {idx}: "
                    f"expected {self.expected_dimension}, got {len(vector)}."
                )
            result.append([float(v) for v in vector])
        return result

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> str:
        """Generate a low-temperature completion via Ollama /api/generate."""
        if not prompt.strip():
            raise ValueError("Prompt must not be empty.")

        payload: dict[str, object] = {
            "model": self.llm_model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if system:
            payload["system"] = system
        if json_mode:
            payload["format"] = "json"

        data = self._post_json("/api/generate", payload)
        output = data.get("response")
        if not isinstance(output, str):
            raise OllamaClientError("Ollama /api/generate response missing 'response' string.")
        return output
