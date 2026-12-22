"""Bounded-memory embedding batching shared by API and background workers."""

from collections.abc import Sequence

from app.ai.ollama_client import EmbeddingProvider


def embed_texts_in_batches(
    provider: EmbeddingProvider,
    texts: Sequence[str],
    *,
    batch_size: int = 32,
) -> list[list[float]]:
    """Embed texts in bounded batches to prevent OOM and provider payload limit errors."""
    if batch_size < 1:
        raise ValueError("embedding batch_size must be >= 1")
    if not texts:
        return []
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        batch = list(texts[start : start + batch_size])
        batch_vectors = provider.embed(batch)
        if len(batch_vectors) != len(batch):
            raise ValueError("Embedding provider returned a different number of vectors than input texts.")
        vectors.extend(batch_vectors)
    return vectors
