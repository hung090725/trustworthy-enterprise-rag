"""pgvector validation, dimension compatibility checks, and re-embedding helpers."""

from collections.abc import Sequence
from dataclasses import dataclass
import math

from app.core.config import settings


@dataclass(frozen=True)
class EmbeddingModelSpec:
    """Explicit specification of an embedding model and its vector contract."""

    model_name: str
    model_version: str
    dimension: int
    metric_type: str = "cosine"  # cosine | l2 | inner_product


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
