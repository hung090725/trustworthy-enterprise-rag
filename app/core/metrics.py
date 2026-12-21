"""Lightweight thread-safe in-process observability metrics (Modular Monolith)."""

from dataclasses import dataclass, field
import threading


@dataclass
class MetricsCollector:
    """Tracks HTTP requests, errors, latency, and RAG verification outcomes."""

    _lock: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    total_requests: int = 0
    error_responses: int = 0
    total_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    status_counts: dict[str, int] = field(default_factory=dict)
    rag_verified_total: int = 0
    rag_partial_total: int = 0
    rag_abstained_total: int = 0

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

    def record_rag_outcome(self, status: str) -> None:
        with self._lock:
            if status == "verified":
                self.rag_verified_total += 1
            elif status == "partially_verified":
                self.rag_partial_total += 1
            elif status == "insufficient_evidence":
                self.rag_abstained_total += 1

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            avg_ms = (self.total_latency_ms / self.total_requests) if self.total_requests else 0.0
            return {
                "http": {
                    "total_requests": self.total_requests,
                    "error_responses": self.error_responses,
                    "avg_latency_ms": round(avg_ms, 2),
                    "max_latency_ms": round(self.max_latency_ms, 2),
                    "status_counts": dict(self.status_counts),
                },
                "rag": {
                    "verified": self.rag_verified_total,
                    "partially_verified": self.rag_partial_total,
                    "insufficient_evidence": self.rag_abstained_total,
                },
            }

    def reset(self) -> None:
        with self._lock:
            self.total_requests = 0
            self.error_responses = 0
            self.total_latency_ms = 0.0
            self.max_latency_ms = 0.0
            self.status_counts.clear()
            self.rag_verified_total = 0
            self.rag_partial_total = 0
            self.rag_abstained_total = 0


metrics_collector = MetricsCollector()
