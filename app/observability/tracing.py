"""OpenTelemetry-compatible Distributed Tracer for end-to-end RAG latency breakdown."""

from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import secrets
import threading
import time
from typing import Iterator


@dataclass(frozen=True)
class TraceSpanRecord:
    trace_id: str
    span_id: str
    parent_span_id: str | None
    name: str
    tenant_id: str
    start_ms: float
    duration_ms: float
    status: str
    attributes: dict[str, object]


class DistributedRagTracer:
    """Zero-dependency W3C TraceContext-compatible span collector for RAG pipeline stages."""

    def __init__(self, max_spans: int = 400) -> None:
        self._lock = threading.Lock()
        self._spans: deque[TraceSpanRecord] = deque(maxlen=max_spans)

    @staticmethod
    def new_trace_id() -> str:
        return secrets.token_hex(16)

    @staticmethod
    def new_span_id() -> str:
        return secrets.token_hex(8)

    @contextmanager
    def start_span(
        self,
        *,
        trace_id: str,
        name: str,
        tenant_id: str,
        parent_span_id: str | None = None,
        attributes: dict[str, object] | None = None,
    ) -> Iterator[dict[str, object]]:
        span_id = self.new_span_id()
        attrs = dict(attributes or {})
        t0 = time.perf_counter()
        status = "OK"
        try:
            yield attrs
        except Exception as exc:
            status = f"ERROR:{type(exc).__name__}"
            raise
        finally:
            dur = round((time.perf_counter() - t0) * 1000.0, 3)
            rec = TraceSpanRecord(
                trace_id=trace_id,
                span_id=span_id,
                parent_span_id=parent_span_id,
                name=name,
                tenant_id=tenant_id,
                start_ms=round(t0 * 1000.0, 3),
                duration_ms=dur,
                status=status,
                attributes=attrs,
            )
            with self._lock:
                self._spans.append(rec)

    def list_traces(self, *, tenant_id: str, limit: int = 20) -> list[dict[str, object]]:
        with self._lock:
            relevant = [s for s in self._spans if s.tenant_id == tenant_id]
        grouped: dict[str, list[dict[str, object]]] = {}
        for s in relevant:
            grouped.setdefault(s.trace_id, []).append(asdict(s))
        traces = [
            {
                "trace_id": tid,
                "total_duration_ms": round(sum(sp["duration_ms"] for sp in spans), 3),
                "spans": spans,
            }
            for tid, spans in grouped.items()
        ]
        return traces[-limit:]


rag_tracer = DistributedRagTracer()
