"""Provider factory switching between Gemini Free API and local Ollama via .env."""

from app.ai.embedding_service import EmbeddingService
from app.ai.gemini_client import GeminiClient
from app.ai.ollama_client import EmbeddingProvider, LLMProvider, OllamaClient
from app.core.config import Settings, settings


def create_embedding_provider(cfg: Settings | None = None) -> EmbeddingProvider:
    """Instantiate the configured EmbeddingProvider ('gemini' default or 'ollama')."""
    active = cfg or settings
    if active.ai_provider == "gemini":
        return GeminiClient(
            api_key=active.gemini_api_key,
            embedding_model=active.gemini_embedding_model,
            llm_model=active.gemini_llm_model,
            expected_dimension=active.embedding_dimension,
            max_retries=active.gemini_max_retries,
            base_delay_seconds=active.gemini_retry_base_delay,
        )
    if active.ai_provider == "ollama":
        return OllamaClient(
            base_url=active.ollama_base_url,
            embedding_model=active.ollama_embedding_model,
            llm_model=active.ollama_llm_model,
            expected_dimension=active.embedding_dimension,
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
        active.gemini_embedding_model if active.ai_provider == "gemini" else active.ollama_embedding_model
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
    """Instantiate the configured LLMProvider ('gemini' default or 'ollama')."""
    active = cfg or settings
    if active.ai_provider == "gemini":
        return GeminiClient(
            api_key=active.gemini_api_key,
            embedding_model=active.gemini_embedding_model,
            llm_model=active.gemini_llm_model,
            expected_dimension=active.embedding_dimension,
            max_retries=active.gemini_max_retries,
            base_delay_seconds=active.gemini_retry_base_delay,
        )
    if active.ai_provider == "ollama":
        return OllamaClient(
            base_url=active.ollama_base_url,
            embedding_model=active.ollama_embedding_model,
            llm_model=active.ollama_llm_model,
            expected_dimension=active.embedding_dimension,
        )
    raise ValueError(f"Unsupported AI_PROVIDER: {active.ai_provider!r}")
