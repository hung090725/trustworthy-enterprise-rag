"""Reranking layer refining top-N hybrid retrieval results before context construction."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
import re
from typing import Protocol
import unicodedata

from app.retrieval.hybrid import RetrievedEvidence, cosine_similarity

_TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip().lower()


@dataclass(frozen=True)
class RerankedEvidence:
    """Evidence item augmented with rerank score while preserving retrieval scores."""

    evidence: RetrievedEvidence
    rerank_score: float


class BaseReranker(Protocol):
    """Protocol for deterministic or semantic rerankers."""

    def rerank(
        self,
        query: str,
        candidates: Sequence[RetrievedEvidence],
        *,
        top_k: int | None = None,
    ) -> list[RetrievedEvidence]: ...


class LexicalPhraseReranker:
    """Lightweight, deterministic cross-feature reranker for Vietnamese & English queries.

    Boosts candidates containing exact multi-word query phrases or high ordered-bigram
    coverage without requiring a heavy local cross-encoder model.
    """

    def rerank(
        self,
        query: str,
        candidates: Sequence[RetrievedEvidence],
        *,
        top_k: int | None = None,
    ) -> list[RetrievedEvidence]:
        """Re-order retrieved candidates by combined RRF + phrase/bigram proximity."""
        if not candidates:
            return []

        norm_query = _normalize(query)
        q_tokens = [t for t in _TOKEN_RE.findall(norm_query) if len(t) >= 2]
        q_bigrams = {
            f"{q_tokens[i]} {q_tokens[i + 1]}" for i in range(len(q_tokens) - 1)
        }

        scored: list[tuple[float, RetrievedEvidence]] = []
        for item in candidates:
            norm_content = _normalize(item.candidate.content)
            phrase_bonus = 0.05 if (len(norm_query) >= 6 and norm_query in norm_content) else 0.0

            bigram_bonus = 0.0
            if q_bigrams:
                hits = sum(1 for bg in q_bigrams if bg in norm_content)
                bigram_bonus = 0.03 * (hits / len(q_bigrams))

            combined = item.rrf_score + phrase_bonus + bigram_bonus
            scored.append((combined, item))

        scored.sort(
            key=lambda pair: (-pair[0], -pair[1].vector_score, -pair[1].lexical_score, pair[1].candidate.evidence_id)
        )
        limited = scored[:top_k] if top_k is not None and top_k > 0 else scored
        return [
            replace(item, rank=idx)
            for idx, (_score, item) in enumerate(limited, start=1)
        ]


class SemanticCrossReranker:
    """Optional embedding-based semantic reranker with automatic fallback to LexicalPhraseReranker."""

    def __init__(self, embedder=None) -> None:
        self._embedder = embedder
        self._lexical_fallback = LexicalPhraseReranker()

    def rerank(
        self,
        query: str,
        candidates: Sequence[RetrievedEvidence],
        *,
        top_k: int | None = None,
    ) -> list[RetrievedEvidence]:
        if not candidates or self._embedder is None:
            return self._lexical_fallback.rerank(query, candidates, top_k=top_k)
        try:
            q_vec = self._embedder.embed([query])[0]
            c_vecs = self._embedder.embed([c.candidate.content for c in candidates])
            scored = []
            for item, c_vec in zip(candidates, c_vecs):
                sem_score = cosine_similarity(q_vec, c_vec)
                combined = item.rrf_score + 0.25 * max(0.0, sem_score)
                scored.append((combined, item))
            scored.sort(key=lambda pair: (-pair[0], pair[1].candidate.evidence_id))
            limited = scored[:top_k] if top_k is not None and top_k > 0 else scored
            return [replace(item, rank=idx) for idx, (_s, item) in enumerate(limited, start=1)]
        except Exception:
            return self._lexical_fallback.rerank(query, candidates, top_k=top_k)
