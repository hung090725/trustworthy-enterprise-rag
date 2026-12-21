"""Unit tests for GeminiClient (768d embeddings, Interactions API, 429 retry, secret masking) and factory."""

from dataclasses import replace
from types import SimpleNamespace
from typing import Any

from google.genai import errors as genai_errors
import pytest

from app.ai.factory import create_embedding_provider, create_llm_provider
from app.ai.gemini_client import GeminiClient, GeminiClientError
from app.ai.ollama_client import OllamaClient
from app.core.config import _validate_settings, settings


class _FakeModelsAPI:
    def __init__(self, handler: Any) -> None:
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    def embed_content(self, *, model: str, contents: Any, config: Any) -> Any:
        self.calls.append({"model": model, "contents": contents, "config": config})
        return self._handler(model=model, contents=contents, config=config)


class _FakeInteractionsAPI:
    def __init__(self, handler: Any) -> None:
        self._handler = handler
        self.calls: list[dict[str, Any]] = []

    def create(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        return self._handler(**kwargs)


class _FakeGenAISDK:
    def __init__(self, embed_handler: Any = None, interact_handler: Any = None) -> None:
        self.models = _FakeModelsAPI(embed_handler or (lambda **_kw: None))
        self.interactions = _FakeInteractionsAPI(interact_handler or (lambda **_kw: None))


def test_gemini_embed_enforces_768_output_dimensionality() -> None:
    def _embed_ok(*, model: str, contents: list[str], config: Any) -> Any:
        assert model == "gemini-embedding-001"
        assert config.output_dimensionality == 768
        return SimpleNamespace(
            embeddings=[SimpleNamespace(values=[0.125] * 768) for _ in contents]
        )

    sdk = _FakeGenAISDK(embed_handler=_embed_ok)
    client = GeminiClient(api_key="dummy-test-key", expected_dimension=768, sdk_client=sdk)

    vectors = client.embed(["quy trình ABC", "chính sách nghỉ phép"])
    assert len(vectors) == 2
    assert len(vectors[0]) == 768
    assert vectors[0][0] == 0.125


def test_gemini_embed_rejects_dimension_mismatch() -> None:
    sdk = _FakeGenAISDK(
        embed_handler=lambda **_kw: SimpleNamespace(
            embeddings=[SimpleNamespace(values=[0.1, 0.2, 0.3])]
        )
    )
    client = GeminiClient(api_key="dummy-test-key", expected_dimension=768, sdk_client=sdk)
    with pytest.raises(GeminiClientError, match="dimension mismatch"):
        client.embed(["hello"])


def test_gemini_generate_uses_interactions_api_without_deprecated_temperature() -> None:
    sdk = _FakeGenAISDK(
        interact_handler=lambda **_kw: SimpleNamespace(output_text='{"claims": []}')
    )
    client = GeminiClient(api_key="dummy-test-key", sdk_client=sdk)

    out = client.generate(
        "Câu hỏi kiểm chứng",
        system="Chỉ trả lời từ bằng chứng",
        temperature=0.0,
        json_mode=True,
    )

    assert out == '{"claims": []}'
    assert len(sdk.interactions.calls) == 1
    sent = sdk.interactions.calls[0]
    assert sent["model"] == "gemini-3.5-flash-lite"
    assert sent["store"] is False
    assert sent["system_instruction"] == "Chỉ trả lời từ bằng chứng"
    assert sent["response_format"]["mime_type"] == "application/json"
    assert "temperature" not in sent


def test_gemini_retries_on_429_rate_limit_and_recovers() -> None:
    attempts = {"count": 0}
    slept: list[float] = []

    def _flaky_interact(**_kw: Any) -> Any:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise genai_errors.ClientError(429, {"error": {"message": "Quota exceeded"}})
        return SimpleNamespace(output_text='{"claims": []}')

    sdk = _FakeGenAISDK(interact_handler=_flaky_interact)
    client = GeminiClient(
        api_key="super-secret-gemini-key-do-not-leak",
        max_retries=3,
        base_delay_seconds=0.5,
        sdk_client=sdk,
        sleep_fn=slept.append,
    )

    result = client.generate("Test retry", json_mode=True)
    assert result == '{"claims": []}'
    assert attempts["count"] == 3
    assert len(slept) == 2


def test_gemini_does_not_retry_400_and_never_leaks_api_key() -> None:
    secret = "AIzaSyFAKE_DO_NOT_LEAK_KEY_999999"
    attempts = {"count": 0}

    def _bad_req(**_kw: Any) -> Any:
        attempts["count"] += 1
        raise genai_errors.ClientError(400, {"error": {"message": f"Bad request with {secret}"}})

    sdk = _FakeGenAISDK(interact_handler=_bad_req)
    client = GeminiClient(api_key=secret, max_retries=3, base_delay_seconds=0.0, sdk_client=sdk)

    assert secret not in repr(client)
    with pytest.raises(GeminiClientError) as exc_info:
        client.generate("Test 400")

    assert attempts["count"] == 1
    assert secret not in str(exc_info.value)


def test_gemini_missing_api_key_fails_cleanly() -> None:
    client = GeminiClient(api_key="")
    with pytest.raises(GeminiClientError, match="GEMINI_API_KEY is not configured"):
        client.generate("Xin chào")


def test_provider_factory_switches_between_gemini_and_ollama() -> None:
    gemini_cfg = replace(settings, ai_provider="gemini", gemini_api_key="dummy")
    ollama_cfg = replace(settings, ai_provider="ollama")

    assert isinstance(create_embedding_provider(gemini_cfg), GeminiClient)
    assert isinstance(create_llm_provider(gemini_cfg), GeminiClient)
    assert isinstance(create_embedding_provider(ollama_cfg), OllamaClient)
    assert isinstance(create_llm_provider(ollama_cfg), OllamaClient)

    with pytest.raises(ValueError, match="AI_PROVIDER"):
        _validate_settings(500, 100, 1024, ai_provider="unknown_vendor")
