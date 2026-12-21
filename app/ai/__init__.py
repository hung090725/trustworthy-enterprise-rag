"""AI provider abstractions, Gemini Free API client, local Ollama client, and factory."""

from app.ai.factory import create_embedding_provider, create_llm_provider
from app.ai.gemini_client import GeminiClient, GeminiClientError
from app.ai.ollama_client import (
    AIProviderError,
    EmbeddingProvider,
    LLMProvider,
    OllamaClient,
    OllamaClientError,
)

__all__ = [
    "AIProviderError",
    "EmbeddingProvider",
    "GeminiClient",
    "GeminiClientError",
    "LLMProvider",
    "OllamaClient",
    "OllamaClientError",
    "create_embedding_provider",
    "create_llm_provider",
]
