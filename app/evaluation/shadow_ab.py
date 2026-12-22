"""Shadow Deployment & A/B Testing Controller for RAG configurations."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import threading


@dataclass
class ShadowExperiment:
    experiment_id: str
    tenant_id: str
    candidate_name: str
    traffic_percent: float = 10.0
    baseline_scores: list[float] = field(default_factory=list)
    candidate_scores: list[float] = field(default_factory=list)
    baseline_latencies_ms: list[float] = field(default_factory=list)
    candidate_latencies_ms: list[float] = field(default_factory=list)


class ShadowExperimentManager:
    """Deterministic traffic-split shadow runner comparing candidate RAG configs against baseline."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._experiments: dict[str, ShadowExperiment] = {}

    def configure(
        self,
        *,
        experiment_id: str,
        tenant_id: str,
        candidate_name: str,
        traffic_percent: float = 10.0,
    ) -> ShadowExperiment:
        pct = max(0.0, min(100.0, float(traffic_percent)))
        exp = ShadowExperiment(
            experiment_id=experiment_id.strip(),
            tenant_id=tenant_id,
            candidate_name=candidate_name.strip(),
            traffic_percent=pct,
        )
        with self._lock:
            self._experiments[exp.experiment_id] = exp
        return exp

    @staticmethod
    def should_sample(request_key: str, traffic_percent: float) -> bool:
        if traffic_percent <= 0:
            return False
        if traffic_percent >= 100:
            return True
        bucket = int(hashlib.sha256(request_key.encode("utf-8")).hexdigest()[:8], 16) % 10000
        return bucket < int(round(traffic_percent * 100))

    def record_observation(
        self,
        *,
        experiment_id: str,
        baseline_score: float,
        candidate_score: float,
        baseline_latency_ms: float,
        candidate_latency_ms: float,
    ) -> None:
        with self._lock:
            exp = self._experiments.get(experiment_id)
            if exp is None:
                raise KeyError(f"Unknown shadow experiment '{experiment_id}'.")
            exp.baseline_scores.append(float(baseline_score))
            exp.candidate_scores.append(float(candidate_score))
            exp.baseline_latencies_ms.append(float(baseline_latency_ms))
            exp.candidate_latencies_ms.append(float(candidate_latency_ms))

    def report(self, experiment_id: str) -> dict[str, object]:
        with self._lock:
            exp = self._experiments.get(experiment_id)
            if exp is None:
                raise KeyError(f"Unknown shadow experiment '{experiment_id}'.")
            n = len(exp.candidate_scores)
            avg_base = round(sum(exp.baseline_scores) / n, 4) if n else 0.0
            avg_cand = round(sum(exp.candidate_scores) / n, 4) if n else 0.0
            avg_base_lat = round(sum(exp.baseline_latencies_ms) / n, 2) if n else 0.0
            avg_cand_lat = round(sum(exp.candidate_latencies_ms) / n, 2) if n else 0.0
            delta = round(avg_cand - avg_base, 4)
            recommendation = "promote" if (n >= 1 and delta >= 0.0) else ("hold" if n == 0 else "reject")
            return {
                "experiment_id": exp.experiment_id,
                "tenant_id": exp.tenant_id,
                "candidate_name": exp.candidate_name,
                "traffic_percent": exp.traffic_percent,
                "sample_count": n,
                "baseline_avg_score": avg_base,
                "candidate_avg_score": avg_cand,
                "quality_delta": delta,
                "baseline_avg_latency_ms": avg_base_lat,
                "candidate_avg_latency_ms": avg_cand_lat,
                "recommendation": recommendation,
            }


shadow_ab_manager = ShadowExperimentManager()
