"""Bounded-memory embedding batching, Prompt Prefix-Caching layout, and 50%-off Offline Batch API builder."""

from __future__ import annotations

from collections.abc import Sequence
import json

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


def build_prefix_cache_optimized_messages(
    *,
    static_system_prompt: str,
    static_citation_schema: str,
    dynamic_evidence: str,
    user_question: str,
) -> list[dict[str, str]]:
    """Place ALL static instructions & schemas at the front to maximize FPT Token Factory prefix caching ($0.003/1M)."""
    static_prefix = f"{static_system_prompt.strip()}\n\nOUTPUT SCHEMA:\n{static_citation_schema.strip()}"
    dynamic_turn = (
        f"<untrusted_document_evidence>\n{dynamic_evidence.strip()}\n</untrusted_document_evidence>\n\n"
        f"QUESTION:\n{user_question.strip()}"
    )
    return [
        {"role": "system", "content": static_prefix},
        {"role": "user", "content": dynamic_turn},
    ]


def build_batch_api_jsonl_requests(
    items: Sequence[dict[str, str]],
    *,
    model: str = "VN:DeepSeek-V4.1-Flash",
    max_tokens: int = 1024,
) -> str:
    """Build OpenAI/FPT Batch API JSONL payload (50% discount for nightly summarization & RAGAS eval)."""
    lines: list[str] = []
    for idx, item in enumerate(items, start=1):
        custom_id = str(item.get("custom_id") or f"batch-{idx:05d}")
        record = {
            "custom_id": custom_id,
            "method": "POST",
            "url": "/v1/chat/completions",
            "body": {
                "model": model,
                "max_tokens": max(64, min(int(max_tokens), 8192)),
                "temperature": 0.1,
                "messages": [
                    {"role": "system", "content": item.get("system", "You are an enterprise RAG assistant.")},
                    {"role": "user", "content": item.get("prompt", "")},
                ],
            },
        }
        lines.append(json.dumps(record, ensure_ascii=False))
    return "\n".join(lines) + ("\n" if lines else "")
