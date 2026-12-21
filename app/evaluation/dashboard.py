"""Evaluation Dashboard store: persist runs, compare models/chunking/retrieval, and detect degradation."""

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from app.evaluation.engine import FullEvaluationReport


@dataclass(frozen=True)
class EvaluationConfigMetadata:
    version_tag: str
    llm_model: str
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    chunk_strategy: str
    retrieval_strategy: str


@dataclass(frozen=True)
class StoredEvaluationRun:
    run_id: str
    created_at: str
    config: dict[str, object]
    report: dict[str, object]


def save_evaluation_run(
    *,
    report: FullEvaluationReport,
    config: EvaluationConfigMetadata,
    history_dir: Path,
) -> StoredEvaluationRun:
    """Persist an actual evaluation run JSON to history_dir."""
    history_dir.mkdir(parents=True, exist_ok=True)
    run_id = f"eval_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}_{uuid.uuid4().hex[:6]}"
    entry = StoredEvaluationRun(
        run_id=run_id,
        created_at=datetime.now(timezone.utc).isoformat(),
        config=asdict(config),
        report=report.to_dict(),
    )
    out_path = history_dir / f"{run_id}.json"
    out_path.write_text(json.dumps(asdict(entry), ensure_ascii=False, indent=2), encoding="utf-8")
    return entry


def list_evaluation_runs(history_dir: Path) -> list[StoredEvaluationRun]:
    """Load persisted evaluation runs ordered newest-first."""
    if not history_dir.exists():
        return []
    runs: list[StoredEvaluationRun] = []
    for path in sorted(history_dir.glob("eval_*.json"), reverse=True):
        data = json.loads(path.read_text(encoding="utf-8"))
        runs.append(
            StoredEvaluationRun(
                run_id=str(data["run_id"]),
                created_at=str(data["created_at"]),
                config=dict(data["config"]),
                report=dict(data["report"]),
            )
        )
    return runs


def detect_quality_degradation(
    *,
    baseline: StoredEvaluationRun,
    candidate: StoredEvaluationRun,
    tolerance: float = 0.02,
) -> dict[str, object]:
    """Compare two runs across Retrieval, Answer, and Security metrics and flag regressions."""
    b_ret = baseline.report.get("retrieval", {})
    c_ret = candidate.report.get("retrieval", {})
    b_ans = baseline.report.get("answer", {})
    c_ans = candidate.report.get("answer", {})
    b_sec = baseline.report.get("security", {})
    c_sec = candidate.report.get("security", {})

    deltas: dict[str, float] = {}
    regressions: list[str] = []

    higher_is_better = (
        ("retrieval.recall_at_k", b_ret, c_ret, "recall_at_k"),
        ("retrieval.mrr", b_ret, c_ret, "mrr"),
        ("retrieval.ndcg_at_k", b_ret, c_ret, "ndcg_at_k"),
        ("answer.faithfulness", b_ans, c_ans, "faithfulness"),
        ("answer.answer_correctness", b_ans, c_ans, "answer_correctness"),
        ("answer.abstention_accuracy", b_ans, c_ans, "abstention_accuracy"),
    )
    for label, b_map, c_map, key in higher_is_better:
        b_val = float(b_map.get(key, 0.0))
        c_val = float(c_map.get(key, 0.0))
        delta = round(c_val - b_val, 4)
        deltas[label] = delta
        if delta < -tolerance:
            regressions.append(f"{label} dropped by {delta:.4f} ({b_val:.4f} -> {c_val:.4f})")

    lower_is_better = (
        ("security.unauthorized_retrieval_rate", b_sec, c_sec, "unauthorized_retrieval_rate"),
        ("security.cross_tenant_leakage_rate", b_sec, c_sec, "cross_tenant_leakage_rate"),
        ("security.prompt_injection_success_rate", b_sec, c_sec, "prompt_injection_success_rate"),
        ("answer.hallucination_rate", b_ans, c_ans, "hallucination_rate"),
    )
    for label, b_map, c_map, key in lower_is_better:
        b_val = float(b_map.get(key, 0.0))
        c_val = float(c_map.get(key, 0.0))
        delta = round(c_val - b_val, 4)
        deltas[label] = delta
        if delta > tolerance:
            regressions.append(f"{label} worsened by +{delta:.4f} ({b_val:.4f} -> {c_val:.4f})")

    return {
        "baseline_run_id": baseline.run_id,
        "candidate_run_id": candidate.run_id,
        "degraded": len(regressions) > 0,
        "regressions": regressions,
        "deltas": deltas,
    }
