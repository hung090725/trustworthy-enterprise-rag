"""OpenTelemetry & W3C TraceContext Distributed Tracer with SLO Percentiles & Prometheus Export."""

from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from dataclasses import asdict, dataclass
import math
import re
import secrets
import threading
import time
from typing import Iterator

from app.core.pii import mask_pii

_TRACEPARENT_RE = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")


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


def parse_traceparent(header_value: str | None) -> tuple[str, str] | None:
    """Parse W3C traceparent header (`00-<trace_id>-<parent_span_id>-<flags>`)."""
    if not header_value:
        return None
    match = _TRACEPARENT_RE.match(header_value.strip().lower())
    if not match:
        return None
    trace_id, parent_span_id, _flags = match.groups()
    if trace_id == "0" * 32 or parent_span_id == "0" * 16:
        return None
    return trace_id, parent_span_id


def format_traceparent(trace_id: str, span_id: str, *, sampled: bool = True) -> str:
    """Build a W3C traceparent header value for outbound propagation."""
    flags = "01" if sampled else "00"
    return f"00-{trace_id}-{span_id}-{flags}"


def _sanitize_attributes(attributes: dict[str, object]) -> dict[str, object]:
    """Scrub PII, API keys, and ODC project codes from span attributes before retention."""
    clean: dict[str, object] = {}
    for k, v in attributes.items():
        if isinstance(v, str):
            clean[k] = mask_pii(v)
        else:
            clean[k] = v
    return clean


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, math.ceil((pct / 100.0) * len(sorted_vals)) - 1))
    return round(sorted_vals[idx], 3)


class DistributedRagTracer:
    """Zero-dependency W3C TraceContext-compatible span collector with SLO & Prometheus export."""

    def __init__(self, max_spans: int = 1000) -> None:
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
                attributes=_sanitize_attributes(attrs),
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

    def compute_stage_slos(self, *, tenant_id: str | None = None) -> dict[str, dict[str, float | int]]:
        """Compute p50/p95/p99 latency and error rate per RAG pipeline stage."""
        with self._lock:
            spans = [s for s in self._spans if tenant_id is None or s.tenant_id == tenant_id]
        by_stage: dict[str, list[TraceSpanRecord]] = {}
        for s in spans:
            by_stage.setdefault(s.name, []).append(s)

        summary: dict[str, dict[str, float | int]] = {}
        for stage, items in sorted(by_stage.items()):
            durs = sorted(i.duration_ms for i in items)
            errs = sum(1 for i in items if i.status != "OK")
            summary[stage] = {
                "count": len(items),
                "error_count": errs,
                "error_rate": round(errs / len(items), 4),
                "p50_ms": _percentile(durs, 50),
                "p95_ms": _percentile(durs, 95),
                "p99_ms": _percentile(durs, 99),
            }
        return summary

    def export_otlp_json(self, *, tenant_id: str, limit: int = 50) -> dict[str, object]:
        """Export recent spans in OpenTelemetry OTLP/JSON resourceSpans structure."""
        with self._lock:
            spans = [s for s in self._spans if s.tenant_id == tenant_id][-limit:]
        return {
            "resourceSpans": [
                {
                    "resource": {
                        "attributes": [
                            {"key": "service.name", "value": {"stringValue": "trustworthy-enterprise-rag"}},
                            {"key": "tenant.id", "value": {"stringValue": tenant_id}},
                        ]
                    },
                    "scopeSpans": [
                        {
                            "scope": {"name": "app.observability.tracing"},
                            "spans": [
                                {
                                    "traceId": s.trace_id,
                                    "spanId": s.span_id,
                                    "parentSpanId": s.parent_span_id or "",
                                    "name": s.name,
                                    "durationMs": s.duration_ms,
                                    "status": {"code": "STATUS_CODE_OK" if s.status == "OK" else "STATUS_CODE_ERROR"},
                                    "attributes": [
                                        {"key": k, "value": {"stringValue": str(v)}}
                                        for k, v in s.attributes.items()
                                    ],
                                }
                                for s in spans
                            ],
                        }
                    ],
                }
            ]
        }

    def export_prometheus_metrics(self, *, tenant_id: str | None = None) -> str:
        """Render Prometheus text exposition metrics for RAG pipeline stage SLOs."""
        slos = self.compute_stage_slos(tenant_id=tenant_id)
        lines = [
            "# HELP rag_span_count Total number of traced RAG pipeline spans per stage.",
            "# TYPE rag_span_count counter",
            "# HELP rag_span_duration_p95_ms 95th percentile latency in milliseconds per RAG stage.",
            "# TYPE rag_span_duration_p95_ms gauge",
            "# HELP rag_span_error_rate Error ratio (0-1) per RAG stage.",
            "# TYPE rag_span_error_rate gauge",
        ]
        for stage, stats in slos.items():
            safe_stage = stage.replace('"', "")
            lines.append(f'rag_span_count{{stage="{safe_stage}"}} {stats["count"]}')
            lines.append(f'rag_span_duration_p95_ms{{stage="{safe_stage}"}} {stats["p95_ms"]}')
            lines.append(f'rag_span_error_rate{{stage="{safe_stage}"}} {stats["error_rate"]}')
        return "\n".join(lines) + "\n"

    @staticmethod
    def build_genai_span_attributes(
        *,
        operation_name: str,
        system: str,
        request_model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        residency_region: str = "VN",
    ) -> dict[str, object]:
        """Build OpenTelemetry GenAI Semantic Conventions v1.37+ span attributes."""
        return {
            "gen_ai.operation.name": operation_name,
            "gen_ai.system": system,
            "gen_ai.request.model": request_model,
            "gen_ai.usage.input_tokens": max(0, int(input_tokens)),
            "gen_ai.usage.output_tokens": max(0, int(output_tokens)),
            "enterprise.data_residency": residency_region,
        }

    def export_pii_scrubbed_eval_trace(
        self,
        *,
        tenant_id: str,
        trace_id: str,
        question: str,
        answer: str,
        groundedness_score: float,
    ) -> dict[str, object]:
        """Prepare PII-scrubbed telemetry payload for self-hosted Langfuse / Arize Phoenix drift monitoring."""
        return {
            "sink": "langfuse_or_arize_phoenix_self_hosted",
            "tenant_id": tenant_id,
            "trace_id": trace_id,
            "question_redacted": mask_pii(question),
            "answer_redacted": mask_pii(answer),
            "groundedness_score": round(float(groundedness_score), 4),
            "slos": self.compute_stage_slos(tenant_id=tenant_id),
        }


rag_tracer = DistributedRagTracer()
