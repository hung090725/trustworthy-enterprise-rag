"""Deterministic retrieval, citation precision, and abstention evaluation metrics."""

from collections.abc import Sequence
from dataclasses import dataclass
import json
import math
from pathlib import Path

from app.core.security import AuthenticatedUser
from app.ingestion.pipeline import IngestionPipeline
from app.rag.evidence_first import EvidenceFirstResult
from app.retrieval.hybrid import EvidenceCandidate, retrieve_authorized_hybrid


@dataclass(frozen=True)
class GoldenQACase:
    """Single golden evaluation item (answerable or unanswerable)."""

    case_id: str
    question: str
    expected_source_files: tuple[str, ...]
    expected_quote: str
    should_abstain: bool
    category: str


@dataclass(frozen=True)
class CaseEvaluationResult:
    """Measured retrieval and abstention outcome for one golden case."""

    case_id: str
    should_abstain: bool
    abstained: bool
    retrieved_files: tuple[str, ...]
    recall_at_k: float | None
    reciprocal_rank: float | None
    quote_hit: bool | None


@dataclass(frozen=True)
class EvaluationReport:
    """Aggregated quantitative metrics across a golden evaluation dataset."""

    total_cases: int
    answerable_cases: int
    unanswerable_cases: int
    top_k: int
    mean_recall_at_k: float
    mean_reciprocal_rank: float
    quote_hit_rate: float
    abstention_accuracy: float
    case_results: tuple[CaseEvaluationResult, ...]


def precision_at_k(
    retrieved_files: Sequence[str],
    expected_files: Sequence[str],
    k: int,
) -> float:
    """Compute Precision@K over the top-K retrieved chunks."""
    if k <= 0:
        raise ValueError("k must be > 0.")
    top_slice = list(retrieved_files[:k])
    if not top_slice:
        return 0.0
    expected = set(expected_files)
    relevant_hits = sum(1 for item in top_slice if item in expected)
    return relevant_hits / len(top_slice)


def ndcg_at_k(
    retrieved_files: Sequence[str],
    expected_files: Sequence[str],
    k: int,
) -> float:
    """Compute binary-relevance NDCG@K over the top-K retrieved positions."""
    if k <= 0:
        raise ValueError("k must be > 0.")
    expected = set(expected_files)
    if not expected:
        return 0.0

    dcg = 0.0
    seen_expected: set[str] = set()
    for idx, src in enumerate(retrieved_files[:k], start=1):
        if src in expected and src not in seen_expected:
            seen_expected.add(src)
            dcg += 1.0 / math.log2(idx + 1)

    ideal_hits = max(1, min(k, len(expected)))
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    return (dcg / idcg) if idcg > 0 else 0.0
def recall_at_k(
    retrieved_files: Sequence[str],
    expected_files: Sequence[str],
    k: int,
) -> float:
    """Compute Recall@K over unique source files in the top-K retrieved results."""
    if k <= 0:
        raise ValueError("k must be > 0.")
    expected = set(expected_files)
    if not expected:
        return 0.0
    top_unique = set(retrieved_files[:k])
    return len(expected & top_unique) / len(expected)


def reciprocal_rank(
    retrieved_files: Sequence[str],
    expected_files: Sequence[str],
) -> float:
    """Compute Reciprocal Rank (1/rank of first relevant file, or 0.0 if absent)."""
    expected = set(expected_files)
    if not expected:
        return 0.0
    for idx, source_file in enumerate(retrieved_files, start=1):
        if source_file in expected:
            return 1.0 / idx
    return 0.0


def citation_precision(result: EvidenceFirstResult) -> float:
    """Return proportion of verified claims among all emitted claims."""
    total = len(result.verified_claims) + len(result.rejected_claims)
    if total == 0:
        return 1.0 if result.status == "insufficient_evidence" else 0.0
    return len(result.verified_claims) / total


def abstention_accuracy(predictions: Sequence[tuple[bool, bool]]) -> float:
    """Compute accuracy of abstention decisions given pairs of (should_abstain, did_abstain)."""
    if not predictions:
        return 0.0
    correct = sum(1 for expected, actual in predictions if expected == actual)
    return correct / len(predictions)


def load_golden_dataset(path: Path) -> list[GoldenQACase]:
    """Load and validate a JSON golden QA evaluation dataset."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("Golden dataset must be a non-empty JSON list.")

    cases: list[GoldenQACase] = []
    for item in raw:
        cases.append(
            GoldenQACase(
                case_id=str(item["case_id"]),
                question=str(item["question"]),
                expected_source_files=tuple(item.get("expected_source_files", [])),
                expected_quote=str(item.get("expected_quote", "")),
                should_abstain=bool(item.get("should_abstain", False)),
                category=str(item.get("category", "general")),
            )
        )
    return cases


def _infer_mock_rbac_metadata(filename: str) -> tuple[str, str | None, tuple[tuple[str, str, str], ...]]:
    low = filename.lower()
    if "_hr" in low:
        return "confidential", "hr", (("department", "hr", "read"),)
    if "_sales" in low:
        return "confidential", "sales", (("department", "sales", "read"),)
    if "_tai_chinh" in low or "_finance" in low:
        return "restricted", "finance", (("department", "finance", "read"),)
    if "_devops" in low or "_it" in low:
        return "internal", "it", ()
    return "internal", None, ()


def build_mock_corpus_candidates(
    data_dir: Path,
    *,
    tenant_id: str = "tenant-abc-demo",
    chunk_size: int = 500,
    chunk_overlap: int = 100,
) -> list[EvidenceCandidate]:
    """Ingest all supported files from data_dir into EvidenceCandidates with RBAC metadata."""
    pipeline = IngestionPipeline()
    candidates: list[EvidenceCandidate] = []
    resolved_dir = data_dir.resolve()
    supported_exts = {".txt", ".md", ".html", ".htm", ".csv", ".pdf", ".docx", ".xlsx"}

    for doc_path in sorted(p for p in resolved_dir.iterdir() if p.is_file() and p.suffix.lower() in supported_exts):
        classification, department, grants = _infer_mock_rbac_metadata(doc_path.name)
        ingested = pipeline.process_file(
            doc_path,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
            allowed_dir=resolved_dir,
        )
        for chunk in ingested.chunks:
            candidates.append(
                EvidenceCandidate(
                    evidence_id=f"{chunk.source_file}#chunk-{chunk.chunk_index}",
                    tenant_id=tenant_id,
                    document_id=chunk.source_file,
                    source_file=chunk.source_file,
                    chunk_index=chunk.chunk_index,
                    content=chunk.content,
                    start_position=chunk.start_position,
                    end_position=chunk.end_position,
                    classification=classification,
                    department=department,
                    grants=grants,
                )
            )
    return candidates


def evaluate_retrieval_and_abstention(
    *,
    dataset: Sequence[GoldenQACase],
    candidates: Sequence[EvidenceCandidate],
    user: AuthenticatedUser,
    top_k: int = 3,
    min_lexical_score: float = 0.25,
) -> EvaluationReport:
    """Run real lexical/hybrid retrieval across golden cases and aggregate metrics."""
    case_results: list[CaseEvaluationResult] = []
    recalls: list[float] = []
    mrrs: list[float] = []
    quote_hits: list[bool] = []
    abstention_pairs: list[tuple[bool, bool]] = []

    for case in dataset:
        hits = retrieve_authorized_hybrid(
            user=user,
            query=case.question,
            candidates=candidates,
            query_embedding=None,
            top_k=top_k,
            min_lexical_score=min_lexical_score,
        )
        retrieved_files = tuple(h.candidate.source_file for h in hits)
        did_abstain = len(hits) == 0
        abstention_pairs.append((case.should_abstain, did_abstain))

        if case.should_abstain:
            case_results.append(
                CaseEvaluationResult(
                    case_id=case.case_id,
                    should_abstain=True,
                    abstained=did_abstain,
                    retrieved_files=retrieved_files,
                    recall_at_k=None,
                    reciprocal_rank=None,
                    quote_hit=None,
                )
            )
        else:
            r_at_k = recall_at_k(retrieved_files, case.expected_source_files, k=top_k)
            rr = reciprocal_rank(retrieved_files, case.expected_source_files)
            q_hit = any(case.expected_quote in h.candidate.content for h in hits) if case.expected_quote else True
            recalls.append(r_at_k)
            mrrs.append(rr)
            quote_hits.append(q_hit)
            case_results.append(
                CaseEvaluationResult(
                    case_id=case.case_id,
                    should_abstain=False,
                    abstained=did_abstain,
                    retrieved_files=retrieved_files,
                    recall_at_k=round(r_at_k, 4),
                    reciprocal_rank=round(rr, 4),
                    quote_hit=q_hit,
                )
            )

    mean_recall = round(sum(recalls) / len(recalls), 4) if recalls else 0.0
    mean_mrr = round(sum(mrrs) / len(mrrs), 4) if mrrs else 0.0
    quote_rate = round(sum(1 for h in quote_hits if h) / len(quote_hits), 4) if quote_hits else 0.0
    abs_acc = round(abstention_accuracy(abstention_pairs), 4)

    return EvaluationReport(
        total_cases=len(dataset),
        answerable_cases=len(recalls),
        unanswerable_cases=len(dataset) - len(recalls),
        top_k=top_k,
        mean_recall_at_k=mean_recall,
        mean_reciprocal_rank=mean_mrr,
        quote_hit_rate=quote_rate,
        abstention_accuracy=abs_acc,
        case_results=tuple(case_results),
    )
