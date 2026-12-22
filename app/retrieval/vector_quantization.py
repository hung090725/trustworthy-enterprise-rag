"""Multi-tier Vector Compression: 2-Phase Binary Quantization (POPCNT XOR 32x) -> halfvec (FP16) Re-scoring."""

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


def pack_binary_bitmask(vec: Sequence[float]) -> int:
    """Pack a float vector into a single Python integer bitmask for O(1) XOR + CPU POPCNT Hamming search."""
    mask = 0
    for v in vec:
        mask = (mask << 1) | (1 if float(v) >= 0.0 else 0)
    return mask


def hamming_distance_popcnt(mask_a: int, mask_b: int) -> int:
    """Compute exact Hamming distance using hardware-accelerated XOR + bit_count() (POPCNT)."""
    return (mask_a ^ mask_b).bit_count()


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
    dim = len(query_vec)
    if dim == 0:
        return []
    q_mask = pack_binary_bitmask(query_vec)
    shortlist_limit = max(top_k, top_k * max(1, oversample_factor))

    binary_candidates: list[tuple[float, str, Sequence[float]]] = []
    for item_id, vec in corpus:
        if len(vec) != dim:
            continue
        dist = hamming_distance_popcnt(q_mask, pack_binary_bitmask(vec))
        b_score = 1.0 - (dist / dim)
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


def two_phase_binary_to_halfvec_search(
    *,
    query_vec: Sequence[float],
    corpus: Sequence[tuple[str, Sequence[float]]],
    phase1_top_k: int = 200,
    phase2_top_k: int = 40,
) -> list[QuantizedSearchHit]:
    """Million-scale 2-phase search: Phase 1 Binary POPCNT Top-200 -> Phase 2 halfvec(FP16) Top-40."""
    if not corpus or phase2_top_k <= 0:
        return []
    dim = len(query_vec)
    if dim == 0:
        return []
    q_mask = pack_binary_bitmask(query_vec)
    q_half = quantize_half_precision(query_vec)

    phase1: list[tuple[float, str, Sequence[float]]] = []
    for item_id, vec in corpus:
        if len(vec) != dim:
            continue
        b_score = 1.0 - (hamming_distance_popcnt(q_mask, pack_binary_bitmask(vec)) / dim)
        phase1.append((b_score, item_id, vec))
    phase1.sort(key=lambda x: (-x[0], x[1]))
    shortlist = phase1[: max(phase2_top_k, phase1_top_k)]

    phase2 = [
        QuantizedSearchHit(
            item_id=item_id,
            binary_score=round(b_score, 6),
            exact_cosine=round(cosine_similarity(q_half, quantize_half_precision(vec)), 6),
        )
        for b_score, item_id, vec in shortlist
    ]
    phase2.sort(key=lambda h: (-h.exact_cosine, -h.binary_score, h.item_id))
    return phase2[:phase2_top_k]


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


def build_pgvector_binary_to_halfvec_sql(
    *,
    dimension: int = 1024,
    phase1_limit: int = 200,
    phase2_limit: int = 40,
) -> str:
    """PostgreSQL pgvector 2-phase SQL: Phase 1 Binary bit(D) Hamming <~> Top-200 -> Phase 2 halfvec(D) Top-40
    with Early-Binding ACL GIN filter (`acl_principals && CAST(:acl_principals AS text[])`)."""
    dim = int(dimension)
    return f"""
    WITH phase1_binary AS (
        SELECT id, document_id, content, embedding
        FROM document_chunks
        WHERE tenant_id = :tenant_id
          AND embedding IS NOT NULL
          AND acl_principals && CAST(:acl_principals AS text[])
        ORDER BY binary_quantize(embedding)::bit({dim}) <~> binary_quantize(CAST(:query_vec AS vector({dim})))::bit({dim})
        LIMIT {int(phase1_limit)}
    )
    SELECT id, document_id, content,
           1.0 - ((embedding::halfvec({dim})) <=> (CAST(:query_vec AS halfvec({dim})))) AS halfvec_cosine
    FROM phase1_binary
    ORDER BY halfvec_cosine DESC
    LIMIT {int(phase2_limit)};
    """.strip()
