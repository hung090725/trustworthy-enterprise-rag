"""End-to-end Evaluation & Regression Gate runner for Retrieval, Abstention, and Latency."""

from dataclasses import asdict, dataclass, replace
from pathlib import Path
import time

from app.ai.ollama_client import EmbeddingProvider
from app.core.config import settings
from app.core.security import AuthenticatedUser
from app.evaluation.metrics import (
    build_mock_corpus_candidates,
    load_golden_dataset,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.retrieval.hybrid import retrieve_authorized_hybrid


@dataclass(frozen=True)
class RegressionThresholds:
    """Minimum acceptable quantitative quality gates for retrieval-stage regression."""

    min_recall_at_k: float = 0.70
    min_mrr: float = 0.70
    min_abstention_accuracy: float = 0.80


@dataclass(frozen=True)
class RegressionSummary:
    """Quantitative regression evaluation report."""

    dataset_name: str
    total_cases: int
    answerable_cases: int
    unanswerable_cases: int
    top_k: int
    mean_recall_at_k: float
    mean_precision_at_k: float
    mean_mrr: float
    mean_ndcg_at_k: float
    abstention_accuracy: float
    avg_latency_ms: float
    passed_gate: bool

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def run_regression_suite(
    *,
    dataset_path: Path | None = None,
    data_dir: Path | None = None,
    top_k: int = 3,
    min_lexical_score: float = 0.25,
    thresholds: RegressionThresholds = RegressionThresholds(),
    embedder: EmbeddingProvider | None = None,
) -> RegressionSummary:
    """Execute deterministic retrieval + abstention regression suite (lexical or full vector+hybrid)."""
    root = Path(__file__).resolve().parent.parent.parent
    ds_path = dataset_path or (root / "data" / "eval" / "abc_corp_golden_qa.json")
    corpus_dir = data_dir or settings.data_dir

    dataset = load_golden_dataset(ds_path)
    candidates = build_mock_corpus_candidates(corpus_dir, tenant_id="tenant-abc-demo")
    if embedder is not None and candidates:
        c_vecs = embedder.embed([c.content for c in candidates])
        candidates = [replace(c, embedding=tuple(vec)) for c, vec in zip(candidates, c_vecs)]
    user = AuthenticatedUser(user_id="eval-runner", tenant_id="tenant-abc-demo", role="viewer", department="it")

    recalls: list[float] = []
    precisions: list[float] = []
    mrrs: list[float] = []
    ndcgs: list[float] = []
    abstention_correct = 0
    latencies_ms: list[float] = []

    for case in dataset:
        t0 = time.perf_counter()
        q_vec = embedder.embed([case.question])[0] if embedder is not None else None
        hits = retrieve_authorized_hybrid(
            user=user,
            query=case.question,
            candidates=candidates,
            query_embedding=q_vec,
            top_k=top_k,
            min_lexical_score=min_lexical_score,
        )
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        did_abstain = len(hits) == 0
        if did_abstain == case.should_abstain:
            abstention_correct += 1

        if not case.should_abstain:
            retrieved_files = [h.candidate.source_file for h in hits]
            recalls.append(recall_at_k(retrieved_files, case.expected_source_files, k=top_k))
            precisions.append(precision_at_k(retrieved_files, case.expected_source_files, k=top_k))
            mrrs.append(reciprocal_rank(retrieved_files, case.expected_source_files))
            ndcgs.append(ndcg_at_k(retrieved_files, case.expected_source_files, k=top_k))

    n_ans = max(1, len(recalls))
    mean_recall = round(sum(recalls) / n_ans, 4)
    mean_precision = round(sum(precisions) / n_ans, 4)
    mean_mrr = round(sum(mrrs) / n_ans, 4)
    mean_ndcg = round(sum(ndcgs) / n_ans, 4)
    abs_acc = round(abstention_correct / max(1, len(dataset)), 4)
    avg_lat = round(sum(latencies_ms) / max(1, len(latencies_ms)), 3)

    passed = (
        mean_recall >= thresholds.min_recall_at_k
        and mean_mrr >= thresholds.min_mrr
        and abs_acc >= thresholds.min_abstention_accuracy
    )

    return RegressionSummary(
        dataset_name=ds_path.name,
        total_cases=len(dataset),
        answerable_cases=len(recalls),
        unanswerable_cases=len(dataset) - len(recalls),
        top_k=top_k,
        mean_recall_at_k=mean_recall,
        mean_precision_at_k=mean_precision,
        mean_mrr=mean_mrr,
        mean_ndcg_at_k=mean_ndcg,
        abstention_accuracy=abs_acc,
        avg_latency_ms=avg_lat,
        passed_gate=passed,
    )
