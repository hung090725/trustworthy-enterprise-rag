"""AI provider abstractions, Gemini Free API client, local Ollama client, and factory."""

from app.ai.embedding_service import (
    EmbeddingBatchResult,
    EmbeddingService,
    EmbeddingUsageStats,
    ReembeddingReport,
    SlidingWindowRateLimiter,
    reembed_tenant_chunks,
)
from app.ai.factory import (
    create_embedding_provider,
    create_embedding_service,
    create_llm_provider,
)
from app.ai.gemini_client import GeminiClient, GeminiClientError
from app.ai.openai_compatible_client import OpenAICompatibleClient, OpenAICompatibleClientError
from app.ai.ollama_client import (
    AIProviderError,
    EmbeddingProvider,
    LLMProvider,
    OllamaClient,
    OllamaClientError,
)

__all__ = [
    "AIProviderError",
    "EmbeddingBatchResult",
    "EmbeddingProvider",
    "EmbeddingService",
    "EmbeddingUsageStats",
    "GeminiClient",
    "GeminiClientError",
    "LLMProvider",
    "OllamaClient",
    "OllamaClientError",
    "OpenAICompatibleClient",
    "OpenAICompatibleClientError",
    "ReembeddingReport",
    "SlidingWindowRateLimiter",
    "create_embedding_provider",
    "create_embedding_service",
    "create_llm_provider",
    "reembed_tenant_chunks",
]
