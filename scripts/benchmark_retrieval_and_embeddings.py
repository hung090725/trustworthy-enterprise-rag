"""Empirical BU-Specific Retrieval & Embedding Benchmark Harness (AACL 2026 / SEA-BED Defense).

Because aggregate multilingual MTEB rankings invert by 20-41% per language (AACL 2026) and
Southeast Asian datasets are sparse/machine-translated (SEA-BED), every BU/ODC MUST benchmark
embedding + retrieval candidates on its own corpus before locking a production model.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.security import AuthenticatedUser
from app.evaluation.engine import load_enterprise_dataset
from app.evaluation.metrics import ndcg_at_k, recall_at_k, reciprocal_rank
from app.retrieval.hybrid import retrieve_authorized_hybrid
from app.retrieval.reranker import LexicalPhraseReranker


@dataclass(frozen=True)
class EmbeddingRouteSpec:
    route_id: str
    provider_track: str
    model_name: str
    dimension: int
    storage_type: str
    cost_per_1m_tokens_usd: float
    supports_sparse: bool
    requires_english_instruction: bool
    recommended_for: str


EMBEDDING_CANDIDATE_ROUTES: tuple[EmbeddingRouteSpec, ...] = (
    EmbeddingRouteSpec(
        route_id="fpt_token_factory_qwen37",
        provider_track="FPT AI Token Factory",
        model_name="Alibaba:Qwen3.7-Text-Embedding",
        dimension=1024,
        storage_type="halfvec(1024)",
        cost_per_1m_tokens_usd=0.07,
        supports_sparse=True,
        requires_english_instruction=False,
        recommended_for="Cloud/Internal FPT Token Factory — 131K context, 201 languages, MRL 256-2560 + sparse.",
    ),
    EmbeddingRouteSpec(
        route_id="self_hosted_bge_m3",
        provider_track="Self-Hosted / Air-Gapped ODC",
        model_name="BAAI/bge-m3",
        dimension=1024,
        storage_type="halfvec(1024)",
        cost_per_1m_tokens_usd=0.0,
        supports_sparse=True,
        requires_english_instruction=False,
        recommended_for="Air-Gapped ODC default — simultaneous dense + sparse + multi-vector (~90% Recall@5 VN hybrid).",
    ),
    EmbeddingRouteSpec(
        route_id="self_hosted_qwen3_emb",
        provider_track="Self-Hosted / Air-Gapped ODC",
        model_name="Qwen/Qwen3-Embedding-0.6B",
        dimension=1024,
        storage_type="halfvec(1024)",
        cost_per_1m_tokens_usd=0.0,
        supports_sparse=False,
        requires_english_instruction=True,
        recommended_for="VI/EN/JA & source code retrieval (MUST use English query instruction to avoid 1-5% drop).",
    ),
    EmbeddingRouteSpec(
        route_id="vn_legal_specialist",
        provider_track="Self-Hosted VN Legal",
        model_name="AITeamVN/Vietnamese_Embedding",
        dimension=1024,
        storage_type="halfvec(1024)",
        cost_per_1m_tokens_usd=0.0,
        supports_sparse=False,
        requires_english_instruction=False,
        recommended_for="Vietnamese legal/regulatory corpora (+27.9% Acc@1 over base BGE-M3 per model card).",
    ),
)


def format_qwen3_english_instruction(
    query: str,
    *,
    task_instruction: str = "Given an enterprise knowledge query, retrieve relevant policy or technical specification passages",
) -> str:
    """Format query with mandatory English instruction prefix for Qwen3-Embedding models."""
    return f"Instruct: {task_instruction}\nQuery: {query.strip()}"


def run_bu_retrieval_baseline(top_k: int = 5) -> dict[str, object]:
    """Run empirical retrieval benchmark on the local BU corpus (comparing RRF vs RRF + Reranker)."""
    from scripts.run_phase3_benchmark_and_deck import TENANT_ID, build_real_corpus_candidates

    cases = [
        c
        for c in load_enterprise_dataset(ROOT / "data" / "eval" / "fpt_phase3_benchmark_40.json")
        if c.expected_documents
    ]
    candidates = build_real_corpus_candidates(ROOT / "data" / "mock_documents")
    reranker = LexicalPhraseReranker()

    def _eval(use_reranker: bool) -> dict[str, float]:
        recalls, mrrs, ndcgs = [], [], []
        for c in cases:
            user = AuthenticatedUser(
                user_id=f"bench-{c.case_id}",
                tenant_id=TENANT_ID,
                role=c.expected_access_role,
                department=c.expected_department,
            )
            hits = retrieve_authorized_hybrid(
                user=user,
                query=c.query,
                candidates=candidates,
                query_embedding=None,
                top_k=top_k * 2 if use_reranker else top_k,
                min_lexical_score=0.20,
            )
            if use_reranker:
                hits = reranker.rerank(c.query, hits, top_k=top_k)
            files = [h.candidate.source_file for h in hits]
            recalls.append(recall_at_k(files, c.expected_documents, k=top_k))
            mrrs.append(reciprocal_rank(files, c.expected_documents))
            ndcgs.append(ndcg_at_k(files, c.expected_documents, k=top_k))
        n = max(1, len(cases))
        return {
            "recall_at_5": round(sum(recalls) / n, 4),
            "mrr": round(sum(mrrs) / n, 4),
            "ndcg_at_5": round(sum(ndcgs) / n, 4),
        }

    return {
        "evaluated_cases": len(cases),
        "embedding_routes": [asdict(r) for r in EMBEDDING_CANDIDATE_ROUTES],
        "hybrid_rrf_only": _eval(use_reranker=False),
        "hybrid_rrf_plus_reranker": _eval(use_reranker=True),
    }


if __name__ == "__main__":
    summary = run_bu_retrieval_baseline(top_k=5)
    print(
        f"BU_RETRIEVAL_BENCHMARK_OK cases={summary['evaluated_cases']} "
        f"rrf={summary['hybrid_rrf_only']} rrf_rerank={summary['hybrid_rrf_plus_reranker']}"
    )
