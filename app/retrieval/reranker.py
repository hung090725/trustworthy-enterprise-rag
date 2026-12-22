"""Reranking layer refining top-N hybrid retrieval results before context construction."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
import re
import threading
import time
from typing import Protocol
import unicodedata

from app.retrieval.hybrid import RetrievedEvidence, cosine_similarity, strip_vietnamese_accents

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
        folded_query = strip_vietnamese_accents(norm_query)
        q_tokens = [t for t in _TOKEN_RE.findall(norm_query) if len(t) >= 2]
        q_bigrams = {
            f"{q_tokens[i]} {q_tokens[i + 1]}" for i in range(len(q_tokens) - 1)
        }

        scored: list[tuple[float, RetrievedEvidence]] = []
        for item in candidates:
            norm_content = _normalize(item.candidate.content)
            folded_content = strip_vietnamese_accents(norm_content)
            phrase_bonus = 0.035 if (len(norm_query) >= 6 and norm_query in norm_content) else 0.0
            if phrase_bonus == 0.0 and len(folded_query) >= 6 and folded_query in folded_content:
                phrase_bonus = 0.02

            bigram_bonus = 0.0
            if q_bigrams:
                hits = sum(1 for bg in q_bigrams if bg in norm_content)
                bigram_bonus = 0.02 * (hits / len(q_bigrams))

            # Preserve strong dense semantic matches (prevents weak lexical noise overriding vector hits)
            dense_guard = 0.04 * max(0.0, item.vector_score)
            combined = item.rrf_score + dense_guard + phrase_bonus + bigram_bonus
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


SUPPORTED_SELF_HOSTED_RERANKERS: dict[str, str] = {
    "BAAI/bge-reranker-v2-m3": "Multilingual VI/EN/JA Cross-Encoder (default ONNX/vLLM microservice)",
    "Qwen/Qwen3-Reranker-0.6B": "Lightweight VI/EN/JA & Code Cross-Encoder",
    "Qwen/Qwen3-Reranker-4B": "High-accuracy VI/EN/JA & Technical Spec Cross-Encoder",
    "namdp-ptit/ViRanker": "Vietnamese specialist Cross-Encoder tuned on MMARCO-VI",
}


class CrossEncoderApiReranker:
    """Multilingual Cross-Encoder reranker client (bge-reranker-v2-m3 / Qwen3-Reranker / ViRanker via ONNX/vLLM).

    Enforces a strict 250ms latency budget (configurable) with a stateful Circuit Breaker
    so slow or unavailable reranker microservices degrade instantaneously to LexicalPhraseReranker.
    """

    def __init__(
        self,
        *,
        endpoint_url: str,
        model: str = "BAAI/bge-reranker-v2-m3",
        api_key: str = "",
        timeout_seconds: float = 0.25,
        failure_threshold: int = 3,
        cooldown_seconds: float = 30.0,
        http_client=None,
    ) -> None:
        self.endpoint_url = endpoint_url.strip()
        self.model = model
        self.api_key = api_key.strip()
        self.timeout_seconds = timeout_seconds
        self.failure_threshold = max(1, int(failure_threshold))
        self.cooldown_seconds = max(1.0, float(cooldown_seconds))
        self._http_client = http_client
        self._fallback = LexicalPhraseReranker()
        self._lock = threading.Lock()
        self._consecutive_failures = 0
        self._circuit_open_until = 0.0

    @property
    def is_circuit_open(self) -> bool:
        with self._lock:
            return time.monotonic() < self._circuit_open_until

    def _record_success(self) -> None:
        with self._lock:
            self._consecutive_failures = 0
            self._circuit_open_until = 0.0

    def _record_failure(self) -> None:
        with self._lock:
            self._consecutive_failures += 1
            if self._consecutive_failures >= self.failure_threshold:
                self._circuit_open_until = time.monotonic() + self.cooldown_seconds

    def rerank(
        self,
        query: str,
        candidates: Sequence[RetrievedEvidence],
        *,
        top_k: int | None = None,
    ) -> list[RetrievedEvidence]:
        if not candidates or not self.endpoint_url or self.is_circuit_open:
            return self._fallback.rerank(query, candidates, top_k=top_k)
        try:
            import httpx

            owned_client = self._http_client is None
            client = self._http_client or httpx.Client(timeout=self.timeout_seconds, trust_env=False)
            headers = {"Content-Type": "application/json"}
            if self.api_key:
                headers["Authorization"] = f"Bearer {self.api_key}"
            try:
                resp = client.post(
                    self.endpoint_url,
                    headers=headers,
                    json={
                        "model": self.model,
                        "query": query,
                        "documents": [c.candidate.content for c in candidates],
                        "top_n": top_k or len(candidates),
                    },
                )
            finally:
                if owned_client:
                    client.close()
            resp.raise_for_status()
            results = resp.json().get("results", [])
            ordered: list[RetrievedEvidence] = []
            seen_idx: set[int] = set()
            for row in sorted(results, key=lambda r: -float(r.get("relevance_score", 0.0))):
                idx = int(row["index"])
                if 0 <= idx < len(candidates) and idx not in seen_idx:
                    seen_idx.add(idx)
                    ordered.append(replace(candidates[idx], rank=len(ordered) + 1))
            if ordered:
                self._record_success()
                return ordered[:top_k] if top_k else ordered
        except Exception:
            self._record_failure()
        return self._fallback.rerank(query, candidates, top_k=top_k)


def get_configured_reranker(
    *,
    provider: str = "auto",
    endpoint_url: str = "",
    model: str = "BAAI/bge-reranker-v2-m3",
    api_key: str = "",
) -> BaseReranker:
    """Select active reranker: Cross-Encoder (e.g. bge-reranker-v2-m3) when configured, else LexicalPhraseReranker."""
    mode = (provider or "auto").strip().lower()
    if mode in {"auto", "cross_encoder"} and endpoint_url.strip():
        return CrossEncoderApiReranker(
            endpoint_url=endpoint_url.strip(),
            model=model or "BAAI/bge-reranker-v2-m3",
            api_key=api_key,
        )
    return LexicalPhraseReranker()
