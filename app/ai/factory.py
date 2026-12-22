"""Provider factory switching between Gemini Free API and local Ollama via .env."""

from functools import lru_cache

from app.ai.embedding_service import EmbeddingService
from app.ai.gemini_client import GeminiClient
from app.ai.ollama_client import EmbeddingProvider, LLMProvider, OllamaClient
from app.ai.openai_compatible_client import OpenAICompatibleClient
from app.core.config import Settings, settings


@lru_cache(maxsize=4)
def _cached_gemini_client(
    api_key: str,
    embedding_model: str,
    llm_model: str,
    expected_dimension: int,
    max_retries: int,
    base_delay_seconds: float,
) -> GeminiClient:
    """Reuse a single GeminiClient (and underlying HTTP socket pool) per config."""
    return GeminiClient(
        api_key=api_key,
        embedding_model=embedding_model,
        llm_model=llm_model,
        expected_dimension=expected_dimension,
        max_retries=max_retries,
        base_delay_seconds=base_delay_seconds,
    )


@lru_cache(maxsize=4)
def _cached_openai_compatible_client(
    base_url: str,
    api_key: str,
    embedding_model: str,
    llm_model: str,
    expected_dimension: int,
    max_retries: int,
    retry_base_delay: float,
) -> OpenAICompatibleClient:
    return OpenAICompatibleClient(
        base_url=base_url,
        api_key=api_key,
        embedding_model=embedding_model,
        llm_model=llm_model,
        expected_dimension=expected_dimension,
        max_retries=max_retries,
        retry_base_delay=retry_base_delay,
    )


@lru_cache(maxsize=4)
def _cached_ollama_client(
    base_url: str,
    embedding_model: str,
    llm_model: str,
    expected_dimension: int,
) -> OllamaClient:
    return OllamaClient(
        base_url=base_url,
        embedding_model=embedding_model,
        llm_model=llm_model,
        expected_dimension=expected_dimension,
    )


def create_embedding_provider(cfg: Settings | None = None) -> EmbeddingProvider:
    """Instantiate or reuse the configured embedding provider."""
    active = cfg or settings
    if active.ai_provider == "gemini":
        return _cached_gemini_client(
            active.gemini_api_key,
            active.gemini_embedding_model,
            active.gemini_llm_model,
            active.embedding_dimension,
            active.gemini_max_retries,
            active.gemini_retry_base_delay,
        )
    if active.ai_provider == "openai_compatible":
        return _cached_openai_compatible_client(
            active.openai_compatible_base_url,
            active.openai_compatible_api_key,
            active.openai_compatible_embedding_model,
            active.openai_compatible_llm_model,
            active.embedding_dimension,
            active.openai_compatible_max_retries,
            active.openai_compatible_retry_base_delay,
        )
    if active.ai_provider == "ollama":
        return _cached_ollama_client(
            active.ollama_base_url,
            active.ollama_embedding_model,
            active.ollama_llm_model,
            active.embedding_dimension,
        )
    if active.ai_provider == "openai_compatible":
        return _cached_openai_compatible_client(
            active.openai_compatible_base_url,
            active.openai_compatible_api_key,
            active.openai_compatible_embedding_model,
            active.openai_compatible_llm_model,
            active.embedding_dimension,
            active.openai_compatible_max_retries,
            active.openai_compatible_retry_base_delay,
        )
    raise ValueError(f"Unsupported AI_PROVIDER: {active.ai_provider!r}")


def create_embedding_service(
    cfg: Settings | None = None,
    *,
    batch_size: int = 32,
    cache_max_entries: int = 2048,
    max_calls_per_minute: int = 60,
    model_version: str = "v1",
) -> EmbeddingService:
    """Instantiate a batching, cached, rate-limited EmbeddingService for the active provider."""
    active = cfg or settings
    provider = create_embedding_provider(active)
    model_name = (
        active.gemini_embedding_model
        if active.ai_provider == "gemini"
        else active.ollama_embedding_model
        if active.ai_provider == "ollama"
        else active.openai_compatible_embedding_model
    )
    return EmbeddingService(
        provider=provider,
        model_name=model_name,
        model_version=model_version,
        expected_dimension=active.embedding_dimension,
        batch_size=batch_size,
        cache_max_entries=cache_max_entries,
        max_calls_per_minute=max_calls_per_minute,
    )


def create_llm_provider(cfg: Settings | None = None) -> LLMProvider:
    """Instantiate or reuse the configured LLM provider."""
    active = cfg or settings
    if active.ai_provider == "gemini":
        return _cached_gemini_client(
            active.gemini_api_key,
            active.gemini_embedding_model,
            active.gemini_llm_model,
            active.embedding_dimension,
            active.gemini_max_retries,
            active.gemini_retry_base_delay,
        )
    if active.ai_provider == "ollama":
        return _cached_ollama_client(
            active.ollama_base_url,
            active.ollama_embedding_model,
            active.ollama_llm_model,
            active.embedding_dimension,
        )
    if active.ai_provider == "openai_compatible":
        return _cached_openai_compatible_client(
            active.openai_compatible_base_url,
            active.openai_compatible_api_key,
            active.openai_compatible_embedding_model,
            active.openai_compatible_llm_model,
            active.embedding_dimension,
            active.openai_compatible_max_retries,
            active.openai_compatible_retry_base_delay,
        )
    raise ValueError(f"Unsupported AI_PROVIDER: {active.ai_provider!r}")
