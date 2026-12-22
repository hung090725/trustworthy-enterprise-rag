"""pgvector validation, halfvec (FP16) quantization, partial tenant HNSW DDL, and re-embedding helpers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import math
import re
import struct

from app.core.config import settings

_SAFE_UUID_OR_SLUG_RE = re.compile(r"^[a-zA-Z0-9_-]{3,64}$")


@dataclass(frozen=True)
class EmbeddingModelSpec:
    """Explicit specification of an embedding model and its vector contract."""

    model_name: str
    model_version: str
    dimension: int
    metric_type: str = "cosine"  # cosine | l2 | inner_product
    storage_precision: str = "halfvec"  # halfvec (FP16) | vector (FP32)


def validate_vector_payload(
    vector: Sequence[float] | None,
    *,
    expected_dimension: int | None = None,
) -> tuple[bool, str]:
    """Validate that an embedding vector is non-null, finite, and matches expected dimension."""
    dim = expected_dimension if expected_dimension is not None else settings.embedding_dimension
    if dim <= 0:
        return False, "invalid_expected_dimension"
    if vector is None:
        return False, "null_vector"
    if len(vector) != dim:
        return False, f"dimension_mismatch:expected={dim},actual={len(vector)}"
    for val in vector:
        if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(float(val)):
            return False, "non_finite_component"
    return True, "ready"


def quantize_to_fp16(vector: Sequence[float]) -> list[float]:
    """Quantize FP32 embedding components to IEEE-754 binary16 (matching pgvector halfvec)."""
    out: list[float] = []
    for v in vector:
        f = float(v)
        # Clamp within IEEE-754 binary16 finite range (-65504.0 .. 65504.0)
        clamped = max(-65504.0, min(65504.0, f))
        packed = struct.pack("<e", clamped)
        out.append(float(struct.unpack("<e", packed)[0]))
    return out


def estimate_halfvec_memory_savings(num_vectors: int, dimension: int = 1024) -> dict[str, float | int]:
    """Estimate RAM/index footprint reduction switching from FP32 vector(D) to FP16 halfvec(D)."""
    n = max(0, int(num_vectors))
    d = max(1, int(dimension))
    # Raw vector bytes + approximate HNSW graph overhead (~25% of raw FP32 / proportional)
    fp32_bytes = n * (d * 4 + 16)
    fp16_bytes = n * (d * 2 + 16)
    savings_pct = round(((fp32_bytes - fp16_bytes) / fp32_bytes) * 100.0, 2) if fp32_bytes > 0 else 0.0
    return {
        "num_vectors": n,
        "dimension": d,
        "fp32_mb": round(fp32_bytes / (1024 * 1024), 2),
        "halfvec_mb": round(fp16_bytes / (1024 * 1024), 2),
        "ram_savings_pct": savings_pct,
    }


def build_partial_tenant_hnsw_index_sql(
    tenant_id: str,
    *,
    dimension: int = 1024,
    use_halfvec: bool = True,
    m: int = 16,
    ef_construction: int = 64,
) -> str:
    """Generate a Partial HNSW Index DDL for high-priority/small ODC tenants to eliminate RLS starvation."""
    clean_tid = tenant_id.strip()
    if not _SAFE_UUID_OR_SLUG_RE.match(clean_tid):
        raise ValueError("Invalid tenant_id format for partial HNSW index DDL.")
    dim = int(dimension)
    if dim <= 0 or dim > 4096:
        raise ValueError("Vector dimension must be between 1 and 4096.")
    safe_idx_suffix = clean_tid.replace("-", "_")[:32]
    if use_halfvec:
        expr = f"(embedding::halfvec({dim})) halfvec_cosine_ops"
        idx_name = f"ix_chunks_halfvec_hnsw_t_{safe_idx_suffix}"
    else:
        expr = "embedding vector_cosine_ops"
        idx_name = f"ix_chunks_vec_hnsw_t_{safe_idx_suffix}"
    return (
        f"CREATE INDEX CONCURRENTLY IF NOT EXISTS {idx_name} "
        f"ON document_chunks USING hnsw ({expr}) "
        f"WITH (m = {int(m)}, ef_construction = {int(ef_construction)}) "
        f"WHERE tenant_id = '{clean_tid}'::uuid;"
    )


def check_reembedding_required(
    *,
    current_model: str,
    current_dimension: int,
    target: EmbeddingModelSpec,
) -> bool:
    """Return True when switching embedding models requires re-indexing chunks."""
    if target.dimension <= 0:
        raise ValueError(f"Target model dimension must be > 0, got: {target.dimension}")
    if target.metric_type not in {"cosine", "l2", "inner_product"}:
        raise ValueError(f"Unsupported metric_type: {target.metric_type!r}")
    return current_model != target.model_name or current_dimension != target.dimension
