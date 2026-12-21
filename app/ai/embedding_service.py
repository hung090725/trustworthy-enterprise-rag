"""Independent Embedding Engineering layer: batching, rate-limit, caching, cost tracking, and re-embedding."""

from collections import OrderedDict, deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
import hashlib
import math
import os
import threading
import time
from typing import Any
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.ollama_client import AIProviderError, EmbeddingProvider
from app.db.models import ChunkEmbedding, DocumentChunk
from app.db.vector_utils import validate_vector_payload


@dataclass(frozen=True)
class EmbeddingPricingRule:
    """Versioned, workload-aware pricing rule separating API usage cost from infra compute cost."""

    provider: str
    model_name: str
    model_version: str
    workload_type: str  # "online_query" | "batch_ingestion" | "reembedding"
    effective_date: str
    api_cost_per_1m_tokens_usd: float
    infra_cost_per_1m_tokens_usd: float


_DEFAULT_PRICING_RULES: tuple[EmbeddingPricingRule, ...] = (
    EmbeddingPricingRule("gemini", "gemini-embedding-001", "v1", "online_query", "2026-01-01", 0.15, 0.01),
    EmbeddingPricingRule("gemini", "gemini-embedding-001", "v1", "batch_ingestion", "2026-01-01", 0.075, 0.01),
    EmbeddingPricingRule("gemini", "text-embedding-004", "v1", "online_query", "2026-01-01", 0.10, 0.01),
    EmbeddingPricingRule("ollama", "nomic-embed-text", "v1", "online_query", "2026-01-01", 0.0, 0.025),
    EmbeddingPricingRule("ollama", "mxbai-embed-large", "v1", "online_query", "2026-01-01", 0.0, 0.035),
)


def resolve_embedding_pricing(
    *,
    model_name: str,
    model_version: str = "v1",
    workload_type: str = "online_query",
    provider_name: str | None = None,
) -> EmbeddingPricingRule:
    """Resolve pricing rule by provider, model, version, workload, and env overrides."""
    inferred_provider = provider_name or ("ollama" if "nomic" in model_name or "mxbai" in model_name else "gemini")
    env_api = os.getenv("EMBEDDING_API_COST_PER_1M_USD")
    env_infra = os.getenv("EMBEDDING_INFRA_COST_PER_1M_USD")

    matched: EmbeddingPricingRule | None = None
    for rule in _DEFAULT_PRICING_RULES:
        if rule.model_name == model_name and rule.model_version == model_version and rule.workload_type == workload_type:
            matched = rule
            break
    if matched is None:
        for rule in _DEFAULT_PRICING_RULES:
            if rule.model_name == model_name:
                matched = rule
                break
    if matched is None:
        matched = EmbeddingPricingRule(
            provider=inferred_provider,
            model_name=model_name,
            model_version=model_version,
            workload_type=workload_type,
            effective_date="2026-01-01",
            api_cost_per_1m_tokens_usd=0.0 if inferred_provider == "ollama" else 0.15,
            infra_cost_per_1m_tokens_usd=0.025 if inferred_provider == "ollama" else 0.01,
        )

    return EmbeddingPricingRule(
        provider=matched.provider,
        model_name=model_name,
        model_version=model_version,
        workload_type=workload_type,
        effective_date=matched.effective_date,
        api_cost_per_1m_tokens_usd=float(env_api) if env_api else matched.api_cost_per_1m_tokens_usd,
        infra_cost_per_1m_tokens_usd=float(env_infra) if env_infra else matched.infra_cost_per_1m_tokens_usd,
    )


def estimate_token_count(text: str) -> int:
    """Estimate token count conservatively (~4 chars/token for mixed Vietnamese/English)."""
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, math.ceil(len(stripped) / 4))


@dataclass(frozen=True)
class EmbeddingUsageStats:
    """Cumulative telemetry for cost (API + infra), cache efficiency, and quota control."""

    total_requests: int
    cache_hits: int
    cache_misses: int
    total_texts_embedded: int
    estimated_tokens: int
    estimated_cost_usd: float
    api_cost_usd: float = 0.0
    infra_cost_usd: float = 0.0


@dataclass(frozen=True)
class EmbeddingBatchResult:
    """Versioned embedding batch output with telemetry."""

    vectors: list[list[float]]
    model_name: str
    model_version: str
    dimension: int
    cache_hits: int
    cache_misses: int
    estimated_tokens: int
    estimated_cost_usd: float
    api_cost_usd: float = 0.0
    infra_cost_usd: float = 0.0
    workload_type: str = "online_query"
    pricing_effective_date: str = "2026-01-01"


class SlidingWindowRateLimiter:
    """Thread-safe RPM rate limiter using monotonic timestamps."""

    def __init__(
        self,
        max_calls_per_minute: int = 60,
        *,
        clock_fn: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        if max_calls_per_minute <= 0:
            raise ValueError("max_calls_per_minute must be > 0.")
        self.max_calls_per_minute = max_calls_per_minute
        self._clock = clock_fn
        self._sleep = sleep_fn
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()

    def acquire(self) -> float:
        """Wait if needed to stay within RPM limit; returns waited seconds."""
        waited = 0.0
        with self._lock:
            now = self._clock()
            while self._timestamps and (now - self._timestamps[0]) >= 60.0:
                self._timestamps.popleft()
            if len(self._timestamps) >= self.max_calls_per_minute:
                sleep_for = max(0.0, 60.0 - (now - self._timestamps[0]))
                if sleep_for > 0:
                    self._sleep(sleep_for)
                    waited += sleep_for
                now = self._clock()
                while self._timestamps and (now - self._timestamps[0]) >= 60.0:
                    self._timestamps.popleft()
            self._timestamps.append(now)
        return waited


class EmbeddingService:
    """Production embedding orchestrator with batching, LRU cache, rate limit, cost guard, and dimension checks."""

    def __init__(
        self,
        provider: EmbeddingProvider,
        *,
        model_name: str = "gemini-embedding-001",
        model_version: str = "v1",
        expected_dimension: int = 768,
        batch_size: int = 32,
        cache_max_entries: int = 2048,
        max_calls_per_minute: int = 60,
        max_tokens_per_call: int = 100_000,
        cost_per_1m_tokens_usd: float | None = None,
        infra_cost_per_1m_tokens_usd: float | None = None,
        workload_type: str = "online_query",
        rate_limiter: SlidingWindowRateLimiter | None = None,
    ) -> None:
        if expected_dimension <= 0:
            raise ValueError("expected_dimension must be > 0.")
        if batch_size <= 0:
            raise ValueError("batch_size must be > 0.")
        if cache_max_entries < 0:
            raise ValueError("cache_max_entries must be >= 0.")
        if max_tokens_per_call <= 0:
            raise ValueError("max_tokens_per_call must be > 0.")

        self.provider = provider
        self.model_name = model_name
        self.model_version = model_version
        self.expected_dimension = expected_dimension
        self.batch_size = batch_size
        self.cache_max_entries = cache_max_entries
        self.max_tokens_per_call = max_tokens_per_call
        self.workload_type = workload_type
        self.pricing_rule = resolve_embedding_pricing(
            model_name=model_name,
            model_version=model_version,
            workload_type=workload_type,
        )
        self.cost_per_1m_tokens_usd = (
            cost_per_1m_tokens_usd
            if cost_per_1m_tokens_usd is not None
            else self.pricing_rule.api_cost_per_1m_tokens_usd
        )
        self.infra_cost_per_1m_tokens_usd = (
            infra_cost_per_1m_tokens_usd
            if infra_cost_per_1m_tokens_usd is not None
            else self.pricing_rule.infra_cost_per_1m_tokens_usd
        )
        self._limiter = rate_limiter or SlidingWindowRateLimiter(max_calls_per_minute=max_calls_per_minute)
        self._cache: OrderedDict[str, list[float]] = OrderedDict()
        self._lock = threading.Lock()
        self._total_requests = 0
        self._cache_hits = 0
        self._cache_misses = 0
        self._total_texts = 0
        self._total_tokens = 0
        self._total_api_cost_usd = 0.0
        self._total_infra_cost_usd = 0.0
        self._total_cost_usd = 0.0

    def _cache_key(self, text: str) -> str:
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return f"{self.model_name}:{self.model_version}:{self.expected_dimension}:{digest}"

    def _validate_vector(self, vec: Sequence[float], idx: int) -> list[float]:
        if len(vec) != self.expected_dimension:
            raise AIProviderError(
                f"Embedding dimension mismatch at index {idx}: "
                f"expected {self.expected_dimension}, got {len(vec)}."
            )
        valid, status = validate_vector_payload(vec, expected_dimension=self.expected_dimension)
        if not valid:
            raise AIProviderError(f"Invalid embedding vector at index {idx}: {status}.")
        return [float(v) for v in vec]

    def embed_with_metadata(self, texts: Sequence[str]) -> EmbeddingBatchResult:
        """Embed texts using LRU cache, batching, rate-limit, and cost/dimension guards."""
        items = list(texts)
        if not items:
            return EmbeddingBatchResult(
                vectors=[],
                model_name=self.model_name,
                model_version=self.model_version,
                dimension=self.expected_dimension,
                cache_hits=0,
                cache_misses=0,
                estimated_tokens=0,
                estimated_cost_usd=0.0,
            )

        call_tokens = sum(estimate_token_count(t) for t in items)
        if call_tokens > self.max_tokens_per_call:
            raise AIProviderError(
                f"Embedding batch rejected by cost/quota guard: {call_tokens} > {self.max_tokens_per_call} tokens."
            )

        resolved: list[list[float] | None] = [None] * len(items)
        missing_indices: list[int] = []
        missing_texts: list[str] = []
        hits = 0

        with self._lock:
            for idx, text in enumerate(items):
                key = self._cache_key(text)
                if key in self._cache:
                    self._cache.move_to_end(key)
                    resolved[idx] = list(self._cache[key])
                    hits += 1
                else:
                    missing_indices.append(idx)
                    missing_texts.append(text)

        misses = len(missing_texts)
        uncached_tokens = sum(estimate_token_count(t) for t in missing_texts)
        api_cost = (uncached_tokens / 1_000_000.0) * self.cost_per_1m_tokens_usd
        infra_cost = (uncached_tokens / 1_000_000.0) * self.infra_cost_per_1m_tokens_usd
        call_cost = api_cost + infra_cost

        # Process uncached items in bounded batches.
        fetched_vectors: list[list[float]] = []
        for start in range(0, misses, self.batch_size):
            batch = missing_texts[start : start + self.batch_size]
            self._limiter.acquire()
            raw_vecs = self.provider.embed(batch)
            if len(raw_vecs) != len(batch):
                raise AIProviderError(
                    f"Provider returned {len(raw_vecs)} vectors for batch of {len(batch)}."
                )
            for b_idx, vec in enumerate(raw_vecs):
                fetched_vectors.append(self._validate_vector(vec, start + b_idx))

        with self._lock:
            for m_idx, vec in zip(missing_indices, fetched_vectors):
                resolved[m_idx] = vec
                if self.cache_max_entries > 0:
                    key = self._cache_key(items[m_idx])
                    self._cache[key] = list(vec)
                    self._cache.move_to_end(key)
                    while len(self._cache) > self.cache_max_entries:
                        self._cache.popitem(last=False)

            self._total_requests += 1
            self._cache_hits += hits
            self._cache_misses += misses
            self._total_texts += len(items)
            self._total_tokens += uncached_tokens
            self._total_api_cost_usd += api_cost
            self._total_infra_cost_usd += infra_cost
            self._total_cost_usd += call_cost

        final_vectors = [v for v in resolved if v is not None]
        return EmbeddingBatchResult(
            vectors=final_vectors,
            model_name=self.model_name,
            model_version=self.model_version,
            dimension=self.expected_dimension,
            cache_hits=hits,
            cache_misses=misses,
            estimated_tokens=uncached_tokens,
            estimated_cost_usd=round(call_cost, 8),
            api_cost_usd=round(api_cost, 8),
            infra_cost_usd=round(infra_cost, 8),
            workload_type=self.workload_type,
            pricing_effective_date=self.pricing_rule.effective_date,
        )

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """Implement EmbeddingProvider protocol cleanly."""
        return self.embed_with_metadata(texts).vectors

    def get_stats(self) -> EmbeddingUsageStats:
        """Return cumulative cache & cost metrics."""
        with self._lock:
            return EmbeddingUsageStats(
                total_requests=self._total_requests,
                cache_hits=self._cache_hits,
                cache_misses=self._cache_misses,
                total_texts_embedded=self._total_texts,
                estimated_tokens=self._total_tokens,
                estimated_cost_usd=round(self._total_cost_usd, 8),
                api_cost_usd=round(self._total_api_cost_usd, 8),
                infra_cost_usd=round(self._total_infra_cost_usd, 8),
            )


@dataclass(frozen=True)
class ReembeddingReport:
    """Summary of a tenant re-embedding migration run."""

    tenant_id: str
    target_model: str
    target_version: str
    target_dimension: int
    chunks_reembedded: int
    deactivated_previous_embeddings: int


def reembed_tenant_chunks(
    session: Session,
    *,
    tenant_id: str | uuid.UUID,
    embedding_service: EmbeddingService,
    batch_size: int = 32,
) -> ReembeddingReport:
    """Re-embed all chunks of a tenant with a new model/version while preserving version history."""
    tid = tenant_id if isinstance(tenant_id, uuid.UUID) else uuid.UUID(str(tenant_id))
    chunks = (
        session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.tenant_id == tid)
            .order_by(DocumentChunk.document_id, DocumentChunk.chunk_index)
        )
        .scalars()
        .all()
    )
    if not chunks:
        return ReembeddingReport(
            tenant_id=str(tid),
            target_model=embedding_service.model_name,
            target_version=embedding_service.model_version,
            target_dimension=embedding_service.expected_dimension,
            chunks_reembedded=0,
            deactivated_previous_embeddings=0,
        )

    chunk_ids = [c.id for c in chunks]
    deactivated = session.execute(
        update(ChunkEmbedding)
        .where(
            ChunkEmbedding.tenant_id == tid,
            ChunkEmbedding.chunk_id.in_(chunk_ids),
            ChunkEmbedding.is_active.is_(True),
        )
        .values(is_active=False)
    ).rowcount or 0

    total_done = 0
    for start in range(0, len(chunks), batch_size):
        slice_chunks = chunks[start : start + batch_size]
        vectors = embedding_service.embed([c.content for c in slice_chunks])
        for chunk, vec in zip(slice_chunks, vectors):
            # Only overwrite legacy DocumentChunk.embedding column if dimension matches schema.
            if len(vec) == embedding_service.expected_dimension:
                try:
                    chunk.embedding = vec
                except Exception:
                    pass
            meta = dict(chunk.metadata_json or {})
            meta["embedding_model"] = embedding_service.model_name
            meta["embedding_version"] = embedding_service.model_version
            chunk.metadata_json = meta

            session.add(
                ChunkEmbedding(
                    tenant_id=tid,
                    chunk_id=chunk.id,
                    model_name=embedding_service.model_name,
                    model_version=embedding_service.model_version,
                    dimension=len(vec),
                    metric_type="cosine",
                    vector_status="ready",
                    embedding=vec,
                    is_active=True,
                )
            )
            total_done += 1

    session.flush()
    return ReembeddingReport(
        tenant_id=str(tid),
        target_model=embedding_service.model_name,
        target_version=embedding_service.model_version,
        target_dimension=embedding_service.expected_dimension,
        chunks_reembedded=total_done,
        deactivated_previous_embeddings=int(deactivated),
    )
