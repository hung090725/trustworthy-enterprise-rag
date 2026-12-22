"""Tests for the new OpenAI-compatible AI provider gateway adapter."""

from dataclasses import replace
import json

import httpx
import pytest

from app.ai.factory import create_embedding_provider, create_llm_provider
from app.ai.openai_compatible_client import (
    OpenAICompatibleClient,
    OpenAICompatibleClientError,
)
from app.core.config import settings


def _client(handler, *, api_key="test-secret", expected_dimension=3, **kwargs):
    http_client = httpx.Client(transport=httpx.MockTransport(handler))
    return OpenAICompatibleClient(
        base_url="https://gateway.example/v1",
        api_key=api_key,
        embedding_model="embed-test",
        llm_model="chat-test",
        expected_dimension=expected_dimension,
        http_client=http_client,
        **kwargs,
    )


def test_embedding_uses_compatible_endpoint_and_restores_index_order():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["auth"] = request.headers.get("Authorization")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"index": 1, "embedding": [0.2, 0.2, 0.2]},
                    {"index": 0, "embedding": [0.1, 0.1, 0.1]},
                ]
            },
        )

    client = _client(handler)
    vectors = client.embed(["first", "second"])

    assert seen["path"] == "/v1/embeddings"
    assert seen["auth"] == "Bearer test-secret"
    assert seen["body"] == {"model": "embed-test", "input": ["first", "second"]}
    assert vectors == [[0.1, 0.1, 0.1], [0.2, 0.2, 0.2]]
    client.close()


def test_chat_completion_passes_system_prompt_and_json_mode():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"claims": []}'}}]},
        )

    client = _client(handler)
    answer = client.generate(
        "Verify these claims",
        system="Only use supplied evidence",
        temperature=0.0,
        json_mode=True,
    )

    assert seen["path"] == "/v1/chat/completions"
    assert seen["body"]["messages"] == [
        {"role": "system", "content": "Only use supplied evidence"},
        {"role": "user", "content": "Verify these claims"},
    ]
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert answer == '{"claims": []}'
    client.close()


def test_embedding_rejects_dimension_mismatch():
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [0.1, 0.2]}]})

    client = _client(handler, expected_dimension=3)
    with pytest.raises(OpenAICompatibleClientError, match="dimension mismatch"):
        client.embed(["hello"])
    client.close()


def test_retry_on_rate_limit_and_sanitize_provider_errors():
    attempts = {"count": 0}
    secret = "must-never-appear-in-error"
    slept = []

    def handler(_request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "0"},
                json={"error": {"message": secret}},
            )
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})

    client = _client(handler, max_retries=1, sleep_fn=slept.append)
    assert client.generate("hello") == "ok"
    assert attempts["count"] == 2
    client.close()

    def bad_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"error": {"message": secret}})

    bad_client = _client(bad_handler, api_key=secret, max_retries=0)
    assert secret not in repr(bad_client)
    with pytest.raises(OpenAICompatibleClientError) as error:
        bad_client.generate("hello")
    assert secret not in str(error.value)
    bad_client.close()


def test_factory_supports_openai_compatible_for_embeddings_and_llm():
    cfg = replace(
        settings,
        ai_provider="openai_compatible",
        openai_compatible_base_url="https://gateway.example/v1",
        openai_compatible_api_key="test",
        openai_compatible_embedding_model="embed-test",
        openai_compatible_llm_model="chat-test",
    )
    assert isinstance(create_embedding_provider(cfg), OpenAICompatibleClient)
    assert isinstance(create_llm_provider(cfg), OpenAICompatibleClient)


def test_invalid_base_url_is_rejected():
    with pytest.raises(ValueError, match=r"absolute HTTP\(S\) URL"):
        OpenAICompatibleClient(base_url="file:///etc/passwd")
