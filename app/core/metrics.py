"""Thread-safe in-process observability metrics: HTTP, DB, Embedding, LLM, Jobs, Retries, and RAG."""

from dataclasses import dataclass, field
from pathlib import Path
import threading

from app.core.resilience import embedding_circuit_breaker, llm_circuit_breaker


def _read_process_rss_mb() -> float | None:
    """Read Linux VmRSS in MB when available to detect memory pressure early."""
    proc_status = Path("/proc/self/status")
    if proc_status.exists():
        try:
            for line in proc_status.read_text(encoding="utf-8", errors="ignore").splitlines():
                if line.startswith("VmRSS:"):
                    kb = int(line.split()[1])
                    return round(kb / 1024.0, 2)
        except (OSError, ValueError, IndexError):
            return None
    return None


@dataclass
class MetricsCollector:
    """Tracks HTTP, DB, Embedding, LLM, Job, Retry, Error, and RAG verification metrics."""

    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    total_requests: int = 0
    error_responses: int = 0
    total_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    status_counts: dict[str, int] = field(default_factory=dict)
    error_codes: dict[str, int] = field(default_factory=dict)

    db_queries_total: int = 0
    db_errors_total: int = 0
    db_latency_ms_total: float = 0.0

    embedding_calls_total: int = 0
    embedding_failures_total: int = 0
    embedding_retries_total: int = 0
    embedding_latency_ms_total: float = 0.0

    llm_calls_total: int = 0
    llm_failures_total: int = 0
    llm_retries_total: int = 0
    llm_latency_ms_total: float = 0.0

    jobs_completed_total: int = 0
    jobs_failed_total: int = 0

    rag_verified_total: int = 0
    rag_partial_total: int = 0
    rag_abstained_total: int = 0

    embedding_tokens_total: int = 0
    llm_input_tokens_total: int = 0
    llm_output_tokens_total: int = 0
    estimated_cost_usd_total: float = 0.0

    def record_http(self, status_code: int, latency_ms: float) -> None:
        with self._lock:
            self.total_requests += 1
            if status_code >= 400:
                self.error_responses += 1
            self.total_latency_ms += latency_ms
            if latency_ms > self.max_latency_ms:
                self.max_latency_ms = latency_ms
            key = str(status_code)
            self.status_counts[key] = self.status_counts.get(key, 0) + 1

    def record_error_code(self, error_code: str) -> None:
        with self._lock:
            self.error_codes[error_code] = self.error_codes.get(error_code, 0) + 1

    def record_db(self, latency_ms: float, *, error: bool = False) -> None:
        with self._lock:
            self.db_queries_total += 1
            self.db_latency_ms_total += latency_ms
            if error:
                self.db_errors_total += 1

    def record_embedding(self, latency_ms: float, *, error: bool = False, retries: int = 0) -> None:
        with self._lock:
            self.embedding_calls_total += 1
            self.embedding_latency_ms_total += latency_ms
            self.embedding_retries_total += max(0, retries)
            if error:
                self.embedding_failures_total += 1

    def record_llm(self, latency_ms: float, *, error: bool = False, retries: int = 0) -> None:
        with self._lock:
            self.llm_calls_total += 1
            self.llm_latency_ms_total += latency_ms
            self.llm_retries_total += max(0, retries)
            if error:
                self.llm_failures_total += 1

    def record_job(self, *, completed: bool) -> None:
        with self._lock:
            if completed:
                self.jobs_completed_total += 1
            else:
                self.jobs_failed_total += 1

    def record_rag_outcome(self, status: str) -> None:
        with self._lock:
            if status == "verified":
                self.rag_verified_total += 1
            elif status == "partially_verified":
                self.rag_partial_total += 1
            elif status == "insufficient_evidence":
                self.rag_abstained_total += 1

    def record_token_cost(
        self,
        *,
        embedding_tokens: int = 0,
        llm_input_tokens: int = 0,
        llm_output_tokens: int = 0,
        estimated_cost_usd: float = 0.0,
    ) -> None:
        with self._lock:
            self.embedding_tokens_total += max(0, embedding_tokens)
            self.llm_input_tokens_total += max(0, llm_input_tokens)
            self.llm_output_tokens_total += max(0, llm_output_tokens)
            self.estimated_cost_usd_total += max(0.0, estimated_cost_usd)

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            avg_ms = (self.total_latency_ms / self.total_requests) if self.total_requests else 0.0
            avg_db = (self.db_latency_ms_total / self.db_queries_total) if self.db_queries_total else 0.0
            avg_emb = (self.embedding_latency_ms_total / self.embedding_calls_total) if self.embedding_calls_total else 0.0
            avg_llm = (self.llm_latency_ms_total / self.llm_calls_total) if self.llm_calls_total else 0.0
            return {
                "http": {
                    "total_requests": self.total_requests,
                    "error_responses": self.error_responses,
                    "avg_latency_ms": round(avg_ms, 2),
                    "max_latency_ms": round(self.max_latency_ms, 2),
                    "status_counts": dict(self.status_counts),
                    "error_codes": dict(self.error_codes),
                },
                "database": {
                    "queries_total": self.db_queries_total,
                    "errors_total": self.db_errors_total,
                    "avg_latency_ms": round(avg_db, 2),
                },
                "embedding": {
                    "calls_total": self.embedding_calls_total,
                    "failures_total": self.embedding_failures_total,
                    "retries_total": self.embedding_retries_total,
                    "avg_latency_ms": round(avg_emb, 2),
                },
                "llm": {
                    "calls_total": self.llm_calls_total,
                    "failures_total": self.llm_failures_total,
                    "retries_total": self.llm_retries_total,
                    "avg_latency_ms": round(avg_llm, 2),
                },
                "jobs": {
                    "completed_total": self.jobs_completed_total,
                    "failed_total": self.jobs_failed_total,
                },
                "rag": {
                    "verified": self.rag_verified_total,
                    "partially_verified": self.rag_partial_total,
                    "insufficient_evidence": self.rag_abstained_total,
                },
                "cost_and_tokens": {
                    "embedding_tokens_total": self.embedding_tokens_total,
                    "llm_input_tokens_total": self.llm_input_tokens_total,
                    "llm_output_tokens_total": self.llm_output_tokens_total,
                    "estimated_cost_usd_total": round(self.estimated_cost_usd_total, 8),
                },
                "circuit_breakers": {
                    "embedding": embedding_circuit_breaker.snapshot().state,
                    "llm": llm_circuit_breaker.snapshot().state,
                },
                "memory": {
                    "process_rss_mb": _read_process_rss_mb(),
                },
            }

    def sync_to_distributed_store(self, worker_id: str = "api-1") -> bool:
        """Persist worker metrics snapshot to Valkey/Redis when REDIS_URL is configured."""
        from app.core.config import settings

        if not settings.redis_url:
            return False
        try:
            import json
            from app.core.distributed_store import get_distributed_store

            get_distributed_store().set(
                f"metrics:worker:{worker_id}",
                json.dumps(self.snapshot(), ensure_ascii=False),
                ttl_seconds=120,
            )
            return True
        except Exception:
            return False

    def reset(self) -> None:
        with self._lock:
            self.total_requests = 0
            self.error_responses = 0
            self.total_latency_ms = 0.0
            self.max_latency_ms = 0.0
            self.status_counts.clear()
            self.error_codes.clear()
            self.db_queries_total = 0
            self.db_errors_total = 0
            self.db_latency_ms_total = 0.0
            self.embedding_calls_total = 0
            self.embedding_failures_total = 0
            self.embedding_retries_total = 0
            self.embedding_latency_ms_total = 0.0
            self.llm_calls_total = 0
            self.llm_failures_total = 0
            self.llm_retries_total = 0
            self.llm_latency_ms_total = 0.0
            self.jobs_completed_total = 0
            self.jobs_failed_total = 0
            self.rag_verified_total = 0
            self.rag_partial_total = 0
            self.rag_abstained_total = 0
            self.embedding_tokens_total = 0
            self.llm_input_tokens_total = 0
            self.llm_output_tokens_total = 0
            self.estimated_cost_usd_total = 0.0


metrics_collector = MetricsCollector()
