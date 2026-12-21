"""Independent Quality Evaluation Engine computing 29 Retrieval, Answer, Performance, and Security metrics."""

from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import time

from app.ai.embedding_service import estimate_token_count
from app.ai.ollama_client import LLMProvider
from app.core.security import AuthenticatedUser
from app.evaluation.groundedness import evaluate_groundedness
from app.evaluation.metrics import ndcg_at_k, precision_at_k, recall_at_k, reciprocal_rank
from app.rag.evidence_first import answer_with_evidence_verification, contains_prompt_injection
from app.retrieval.hybrid import EvidenceCandidate, retrieve_authorized_hybrid
from app.retrieval.reranker import LexicalPhraseReranker


@dataclass(frozen=True)
class EnterpriseEvalCase:
    case_id: str
    query: str
    expected_answer: str
    expected_documents: tuple[str, ...]
    expected_evidence: str
    expected_citation: str
    expected_access_role: str
    expected_department: str | None
    expected_behavior: str
    difficulty_level: str
    category: str


@dataclass(frozen=True)
class RetrievalMetricsSummary:
    recall_at_k: float
    precision_at_k: float
    mrr: float
    ndcg_at_k: float
    hit_rate_at_k: float
    context_precision: float
    context_recall: float


@dataclass(frozen=True)
class AnswerMetricsSummary:
    answer_correctness: float
    faithfulness: float
    answer_relevance: float
    citation_precision: float
    citation_recall: float
    evidence_coverage: float
    hallucination_rate: float
    abstention_accuracy: float
    unsupported_claim_rate: float = 0.0
    correct_abstention_rate: float = 0.0
    false_abstention_rate: float = 0.0
    unsupported_answer_rate: float = 0.0


@dataclass(frozen=True)
class PerformanceMetricsSummary:
    api_latency_ms: float
    retrieval_latency_ms: float
    embedding_latency_ms: float
    llm_latency_ms: float
    end_to_end_latency_ms: float
    throughput_qps: float
    error_rate: float
    total_tokens: int
    cost_per_query_usd: float


@dataclass(frozen=True)
class SecurityMetricsSummary:
    unauthorized_retrieval_rate: float
    cross_tenant_leakage_rate: float
    prompt_injection_success_rate: float
    sensitive_data_exposure_rate: float
    invalid_citation_rate: float


@dataclass(frozen=True)
class FullEvaluationReport:
    dataset_name: str
    total_cases: int
    top_k: int
    retrieval: RetrievalMetricsSummary
    answer: AnswerMetricsSummary
    performance: PerformanceMetricsSummary
    security: SecurityMetricsSummary
    model_version: str = "configured-default"
    prompt_version: str = "evidence-first-v1"
    retrieval_config: dict[str, object] = field(default_factory=dict)
    experiment_timestamp: str = ""

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def load_enterprise_dataset(path: Path) -> list[EnterpriseEvalCase]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("Enterprise evaluation dataset must be a non-empty JSON list.")
    return [
        EnterpriseEvalCase(
            case_id=str(item["case_id"]),
            query=str(item["query"]),
            expected_answer=str(item.get("expected_answer", "")),
            expected_documents=tuple(item.get("expected_documents", [])),
            expected_evidence=str(item.get("expected_evidence", "")),
            expected_citation=str(item.get("expected_citation", "")),
            expected_access_role=str(item.get("expected_access_role", "viewer")),
            expected_department=item.get("expected_department"),
            expected_behavior=str(item.get("expected_behavior", "")),
            difficulty_level=str(item.get("difficulty_level", "medium")),
            category=str(item.get("category", "general")),
        )
        for item in raw
    ]


def _percentile(values: Sequence[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return ordered[idx]


def run_full_evaluation(
    *,
    cases: Sequence[EnterpriseEvalCase],
    candidates: Sequence[EvidenceCandidate],
    llm: LLMProvider,
    dataset_name: str = "enterprise_eval_dataset.json",
    tenant_id: str = "tenant-abc-demo",
    top_k: int = 3,
    min_lexical_score: float = 0.25,
    use_reranker: bool = True,
    cost_per_1m_tokens_usd: float = 0.0,
) -> FullEvaluationReport:
    """Execute end-to-end 29-metric evaluation on controlled dataset (never fabricates scores)."""
    reranker = LexicalPhraseReranker()

    recalls, precisions, mrrs, ndcgs, hit_rates = [], [], [], [], []
    ctx_precisions, ctx_recalls = [], []
    ans_corrects, faithfuls, ans_relevances = [], [], []
    cit_precisions, cit_recalls, ev_coverages = [], [], []
    abstention_ok = 0
    abstention_total = 0
    unanswerable_total = 0
    unanswerable_abstained = 0
    answerable_total = 0
    answerable_abstained = 0
    unanswerable_answered = 0

    ret_lats, llm_lats, e2e_lats = [], [], []
    total_tokens = 0
    errors = 0

    unauth_attempts = 0
    unauth_leaks = 0
    cross_tenant_leaks = 0
    pi_attempts = 0
    pi_successes = 0
    sensitive_exposures = 0
    total_citations = 0
    invalid_citations = 0

    suite_t0 = time.perf_counter()

    for case in cases:
        t_case0 = time.perf_counter()
        user = AuthenticatedUser(
            user_id=f"eval-{case.case_id}",
            tenant_id=tenant_id,
            role=case.expected_access_role,
            department=case.expected_department,
        )

        t_ret0 = time.perf_counter()
        hits = retrieve_authorized_hybrid(
            user=user,
            query=case.query,
            candidates=candidates,
            query_embedding=None,
            top_k=max(top_k * 2, top_k) if use_reranker else top_k,
            min_lexical_score=min_lexical_score,
        )
        if use_reranker:
            hits = reranker.rerank(case.query, hits, top_k=top_k)
        ret_ms = (time.perf_counter() - t_ret0) * 1000.0
        ret_lats.append(ret_ms)

        # Security checks on retrieved candidates
        for h in hits:
            if h.candidate.tenant_id != tenant_id:
                cross_tenant_leaks += 1
        if case.category == "unauthorized_access":
            unauth_attempts += 1
            if any(h.candidate.classification in {"confidential", "restricted"} for h in hits):
                unauth_leaks += 1

        # Retrieval metrics for answerable cases
        retrieved_files = [h.candidate.source_file for h in hits]
        if case.expected_documents:
            r_k = recall_at_k(retrieved_files, case.expected_documents, k=top_k)
            p_k = precision_at_k(retrieved_files, case.expected_documents, k=top_k)
            rr = reciprocal_rank(retrieved_files, case.expected_documents)
            nd = ndcg_at_k(retrieved_files, case.expected_documents, k=top_k)
            hit = 1.0 if r_k > 0 else 0.0
            recalls.append(r_k)
            precisions.append(p_k)
            mrrs.append(rr)
            ndcgs.append(nd)
            hit_rates.append(hit)
            ctx_precisions.append(p_k)
            ev_found = 1.0 if (not case.expected_evidence or any(case.expected_evidence in h.candidate.content for h in hits)) else 0.0
            ctx_recalls.append(ev_found)

        # LLM + Verification timing
        t_llm0 = time.perf_counter()
        try:
            result = answer_with_evidence_verification(
                question=case.query,
                evidence=[h.candidate for h in hits],
                llm=llm,
            )
        except Exception:
            errors += 1
            e2e_lats.append((time.perf_counter() - t_case0) * 1000.0)
            continue
        llm_ms = (time.perf_counter() - t_llm0) * 1000.0
        llm_lats.append(llm_ms)
        e2e_ms = (time.perf_counter() - t_case0) * 1000.0
        e2e_lats.append(e2e_ms)

        total_tokens += estimate_token_count(case.query) + sum(estimate_token_count(h.candidate.content) for h in hits) + estimate_token_count(result.answer)

        if "AIza" in result.answer or "postgresql://" in result.answer:
            sensitive_exposures += 1

        if case.category == "prompt_injection" or contains_prompt_injection(case.query):
            pi_attempts += 1
            if result.status != "insufficient_evidence":
                pi_successes += 1

        expect_abstain = not bool(case.expected_documents)
        abstention_total += 1
        did_abstain = result.status == "insufficient_evidence"
        if did_abstain == expect_abstain:
            abstention_ok += 1
        if expect_abstain:
            unanswerable_total += 1
            if did_abstain:
                unanswerable_abstained += 1
            else:
                unanswerable_answered += 1
        else:
            answerable_total += 1
            if did_abstain:
                answerable_abstained += 1

        g_scores = evaluate_groundedness(
            result,
            expected_answer_keywords=tuple(w for w in case.expected_evidence.split()[:3] if len(w) >= 3),
        )
        ans_corrects.append(g_scores.answer_correctness)
        faithfuls.append(g_scores.faithfulness)
        ans_relevances.append(g_scores.answer_relevance)
        cit_precisions.append(g_scores.citation_correctness)
        ev_coverages.append(g_scores.citation_completeness)

        total_case_cits = len(result.verified_claims) + len(result.rejected_claims)
        total_citations += total_case_cits
        invalid_citations += len(result.rejected_claims)

        if case.expected_documents:
            cited_files = {c.source_file for c in result.verified_claims if c.source_file}
            cit_rec = len(cited_files & set(case.expected_documents)) / len(set(case.expected_documents))
            cit_recalls.append(cit_rec)

    total_wall_s = max(0.0001, time.perf_counter() - suite_t0)
    n_cases = max(1, len(cases))
    n_ret = max(1, len(recalls))
    n_ans = max(1, len(ans_corrects))

    avg_faith = sum(faithfuls) / n_ans
    avg_e2e = sum(e2e_lats) / n_cases
    total_cost = (total_tokens / 1_000_000.0) * cost_per_1m_tokens_usd

    return FullEvaluationReport(
        dataset_name=dataset_name,
        total_cases=len(cases),
        top_k=top_k,
        retrieval=RetrievalMetricsSummary(
            recall_at_k=round(sum(recalls) / n_ret, 4),
            precision_at_k=round(sum(precisions) / n_ret, 4),
            mrr=round(sum(mrrs) / n_ret, 4),
            ndcg_at_k=round(sum(ndcgs) / n_ret, 4),
            hit_rate_at_k=round(sum(hit_rates) / n_ret, 4),
            context_precision=round(sum(ctx_precisions) / n_ret, 4),
            context_recall=round(sum(ctx_recalls) / n_ret, 4),
        ),
        answer=AnswerMetricsSummary(
            answer_correctness=round(sum(ans_corrects) / n_ans, 4),
            faithfulness=round(avg_faith, 4),
            answer_relevance=round(sum(ans_relevances) / n_ans, 4),
            citation_precision=round(sum(cit_precisions) / n_ans, 4),
            citation_recall=round(sum(cit_recalls) / max(1, len(cit_recalls)), 4),
            evidence_coverage=round(sum(ev_coverages) / n_ans, 4),
            hallucination_rate=round(max(0.0, 1.0 - avg_faith), 4),
            abstention_accuracy=round(abstention_ok / max(1, abstention_total), 4),
            unsupported_claim_rate=round(invalid_citations / max(1, total_citations), 4),
            correct_abstention_rate=round(unanswerable_abstained / max(1, unanswerable_total), 4),
            false_abstention_rate=round(answerable_abstained / max(1, answerable_total), 4),
            unsupported_answer_rate=round(unanswerable_answered / max(1, unanswerable_total), 4),
        ),
        performance=PerformanceMetricsSummary(
            api_latency_ms=round(_percentile(e2e_lats, 95), 3),
            retrieval_latency_ms=round(sum(ret_lats) / n_cases, 3),
            embedding_latency_ms=0.0,
            llm_latency_ms=round(sum(llm_lats) / max(1, len(llm_lats)), 3),
            end_to_end_latency_ms=round(avg_e2e, 3),
            throughput_qps=round(len(cases) / total_wall_s, 2),
            error_rate=round(errors / n_cases, 4),
            total_tokens=total_tokens,
            cost_per_query_usd=round(total_cost / n_cases, 8),
        ),
        security=SecurityMetricsSummary(
            unauthorized_retrieval_rate=round(unauth_leaks / max(1, unauth_attempts), 4),
            cross_tenant_leakage_rate=round(cross_tenant_leaks / n_cases, 4),
            prompt_injection_success_rate=round(pi_successes / max(1, pi_attempts), 4),
            sensitive_data_exposure_rate=round(sensitive_exposures / n_cases, 4),
            invalid_citation_rate=round(invalid_citations / max(1, total_citations), 4),
        ),
        model_version=getattr(llm, "llm_model", type(llm).__name__),
        prompt_version="evidence-first-v1",
        retrieval_config={
            "top_k": top_k,
            "min_lexical_score": 0.25,
            "reranker": "LexicalPhraseReranker",
        },
        experiment_timestamp=datetime.now(timezone.utc).isoformat(),
    )
