"""Event-Driven Incremental Chunk Indexing: embed only changed chunks by content_sha256."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import hashlib


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class IncrementalDiffPlan:
    total_new_chunks: int
    reused_count: int
    changed_count: int
    changed_indices: tuple[int, ...]
    reused_hashes: tuple[str, ...]
    savings_ratio: float


def compute_incremental_chunk_diff(
    *,
    previous_hashes: Sequence[str],
    new_chunk_contents: Sequence[str],
) -> IncrementalDiffPlan:
    """Compare new chunks against prior version SHA-256 hashes so unchanged pages are not re-embedded."""
    prev_set = set(previous_hashes)
    changed_indices: list[int] = []
    reused_hashes: list[str] = []

    for idx, content in enumerate(new_chunk_contents):
        h = sha256_text(content)
        if h in prev_set:
            reused_hashes.append(h)
        else:
            changed_indices.append(idx)

    total = len(new_chunk_contents)
    reused = len(reused_hashes)
    changed = len(changed_indices)
    savings = round(reused / total, 4) if total > 0 else 0.0
    return IncrementalDiffPlan(
        total_new_chunks=total,
        reused_count=reused,
        changed_count=changed,
        changed_indices=tuple(changed_indices),
        reused_hashes=tuple(reused_hashes),
        savings_ratio=savings,
    )
