"""Multi-tier Vector Compression: IEEE-754 halfvec (float16) & Binary Quantization + Oversample Re-scoring."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import struct

from app.retrieval.hybrid import cosine_similarity


def quantize_half_precision(vec: Sequence[float]) -> list[float]:
    """Compress float32 vector to IEEE-754 binary16 (halfvec) precision (~2x RAM reduction)."""
    return [struct.unpack("<e", struct.pack("<e", max(-65504.0, min(65504.0, float(v)))))[0] for v in vec]


def quantize_binary(vec: Sequence[float]) -> tuple[int, ...]:
    """Compress float vector to 1-bit-per-dimension binary signature (~32x RAM reduction vs float32)."""
    return tuple(1 if float(v) >= 0.0 else 0 for v in vec)


def binary_hamming_similarity(q_bits: Sequence[int], doc_bits: Sequence[int]) -> float:
    """Compute normalized Hamming similarity in [0.0, 1.0] between two binary signatures."""
    if not q_bits or len(q_bits) != len(doc_bits):
        return 0.0
    matches = sum(1 for a, b in zip(q_bits, doc_bits) if a == b)
    return matches / len(q_bits)


@dataclass(frozen=True)
class QuantizedSearchHit:
    item_id: str
    binary_score: float
    exact_cosine: float


def oversample_and_rescore(
    *,
    query_vec: Sequence[float],
    corpus: Sequence[tuple[str, Sequence[float]]],
    top_k: int = 10,
    oversample_factor: int = 10,
) -> list[QuantizedSearchHit]:
    """Two-stage search: fast Binary Quantization shortlist (Top-K * oversample) -> exact float re-score."""
    if not corpus or top_k <= 0:
        return []
    q_bits = quantize_binary(query_vec)
    shortlist_limit = max(top_k, top_k * max(1, oversample_factor))

    binary_candidates: list[tuple[float, str, Sequence[float]]] = []
    for item_id, vec in corpus:
        b_score = binary_hamming_similarity(q_bits, quantize_binary(vec))
        binary_candidates.append((b_score, item_id, vec))

    binary_candidates.sort(key=lambda x: (-x[0], x[1]))
    shortlist = binary_candidates[:shortlist_limit]

    rescored = [
        QuantizedSearchHit(
            item_id=item_id,
            binary_score=round(b_score, 6),
            exact_cosine=round(cosine_similarity(query_vec, vec), 6),
        )
        for b_score, item_id, vec in shortlist
    ]
    rescored.sort(key=lambda h: (-h.exact_cosine, -h.binary_score, h.item_id))
    return rescored[:top_k]


def build_pgvector_oversample_rescore_sql(*, oversample_k: int = 100, top_k: int = 10) -> str:
    """Return SQL template using halfvec(768) HNSW shortlist + exact vector(768) cosine re-scoring."""
    return f"""
    WITH shortlist AS (
        SELECT id, document_id, content, embedding
        FROM document_chunks
        WHERE tenant_id = :tenant_id
          AND embedding IS NOT NULL
        ORDER BY (embedding::halfvec(768)) <=> (:query_vec::halfvec(768))
        LIMIT {int(oversample_k)}
    )
    SELECT id, document_id, content,
           1.0 - (embedding <=> (:query_vec::vector(768))) AS exact_cosine
    FROM shortlist
    ORDER BY exact_cosine DESC
    LIMIT {int(top_k)}
    """.strip()
