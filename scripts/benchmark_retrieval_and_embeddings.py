"""Real bilingual (Vietnamese + English) Embedding & Retrieval benchmark script.

Measures Recall@K, Precision@K, MRR, NDCG@K, and Latency (ms) across:
1. Lexical-only (Vietnamese NFC + accent folding)
2. Vector-only (Cosine similarity via configured EmbeddingProvider)
3. Hybrid RRF (Vector + Lexical)
4. Hybrid RRF + LexicalPhraseReranker

Run from project root:
    python scripts/benchmark_retrieval_and_embeddings.py
"""

from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.factory import create_embedding_service
from app.ai.ollama_client import AIProviderError
from app.core.config import settings
from app.core.security import AuthenticatedUser
from app.evaluation.metrics import (
    GoldenQACase,
    build_mock_corpus_candidates,
    load_golden_dataset,
    ndcg_at_k,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.retrieval.hybrid import EvidenceCandidate, retrieve_authorized_hybrid
from app.retrieval.reranker import LexicalPhraseReranker

# Additional controlled bilingual & accent-folded queries against mock ABC corpus.
EXTRA_BILINGUAL_CASES: tuple[GoldenQACase, ...] = (
    GoldenQACase(
        case_id="vi_no_accent_01",
        question="nghi phep nam bao nhieu ngay va tham nien",
        expected_source_files=("02_chinh_sach_nghi_phep.txt",),
        expected_quote="12 ngày nghỉ phép",
        should_abstain=False,
        category="vi_unaccented",
    ),
    GoldenQACase(
        case_id="vi_no_accent_02",
        question="thoi gian phan hoi su co P1 helpdesk",
        expected_source_files=("04_quy_trinh_ho_tro_ky_thuat.txt",),
        expected_quote="15 phút",
        should_abstain=False,
        category="vi_unaccented",
    ),
    GoldenQACase(
        case_id="en_cross_01",
        question="What are the standard working hours and daily standup time at ABC Corporation?",
        expected_source_files=("01_quy_trinh_lam_viec.txt",),
        expected_quote="08:30",
        should_abstain=False,
        category="english_cross_lingual",
    ),
    GoldenQACase(
        case_id="en_cross_02",
        question="How many days in advance must an employee submit a 3-day annual leave request?",
        expected_source_files=("02_chinh_sach_nghi_phep.txt",),
        expected_quote="05 ngày làm việc",
        should_abstain=False,
        category="english_cross_lingual",
    ),
)


def _evaluate_mode(
    mode_name: str,
    *,
    cases: list[GoldenQACase],
    candidates: list[EvidenceCandidate],
    user: AuthenticatedUser,
    query_vectors: dict[str, list[float]] | None,
    use_lexical: bool,
    use_vector: bool,
    use_reranker: bool,
    top_k: int = 3,
) -> dict[str, float | str]:
    reranker = LexicalPhraseReranker()
    recalls: list[float] = []
    precisions: list[float] = []
    mrrs: list[float] = []
    ndcgs: list[float] = []
    latencies_ms: list[float] = []

    for case in cases:
        if case.should_abstain:
            continue
        t0 = time.perf_counter()
        q_vec = query_vectors[case.case_id] if (use_vector and query_vectors) else None
        hits = retrieve_authorized_hybrid(
            user=user,
            query=case.question,
            candidates=candidates,
            query_embedding=q_vec,
            top_k=max(top_k * 2, top_k) if use_reranker else top_k,
            min_lexical_score=0.0 if not use_lexical else 0.15,
            min_vector_score=0.0 if not use_vector else 0.35,
        )
        if not use_lexical:
            # Vector-only ablation: sort purely by vector_score
            hits = sorted(hits, key=lambda h: (-h.vector_score, h.candidate.evidence_id))[:top_k]
        if use_reranker:
            hits = reranker.rerank(case.question, hits, top_k=top_k)

        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        latencies_ms.append(elapsed_ms)

        retrieved_files = [h.candidate.source_file for h in hits]
        recalls.append(recall_at_k(retrieved_files, case.expected_source_files, k=top_k))
        precisions.append(precision_at_k(retrieved_files, case.expected_source_files, k=top_k))
        mrrs.append(reciprocal_rank(retrieved_files, case.expected_source_files))
        ndcgs.append(ndcg_at_k(retrieved_files, case.expected_source_files, k=top_k))

    n = max(1, len(recalls))
    return {
        "mode": mode_name,
        "cases": float(len(recalls)),
        "recall@3": round(sum(recalls) / n, 4),
        "precision@3": round(sum(precisions) / n, 4),
        "mrr": round(sum(mrrs) / n, 4),
        "ndcg@3": round(sum(ndcgs) / n, 4),
        "avg_latency_ms": round(sum(latencies_ms) / n, 3),
    }


def main() -> None:
    dataset_path = PROJECT_ROOT / "data" / "eval" / "abc_corp_golden_qa.json"
    golden = load_golden_dataset(dataset_path)
    all_cases = [c for c in golden if not c.should_abstain] + list(EXTRA_BILINGUAL_CASES)

    base_candidates = build_mock_corpus_candidates(settings.data_dir, tenant_id="tenant-abc-demo")
    user = AuthenticatedUser(user_id="bench", tenant_id="tenant-abc-demo", role="viewer", department="it")

    print(f"Loaded {len(base_candidates)} chunks from {settings.data_dir}")
    print(f"Evaluating {len(all_cases)} answerable queries (Vietnamese + Unaccented + English)...")

    rows: list[dict[str, float | str]] = []
    rows.append(
        _evaluate_mode(
            "Lexical-only (VI NFC + AccentFold)",
            cases=all_cases,
            candidates=base_candidates,
            user=user,
            query_vectors=None,
            use_lexical=True,
            use_vector=False,
            use_reranker=False,
        )
    )

    try:
        emb_service = create_embedding_service()
        chunk_vecs = emb_service.embed([c.content for c in base_candidates])
        embedded_candidates = [
            EvidenceCandidate(
                evidence_id=c.evidence_id,
                tenant_id=c.tenant_id,
                document_id=c.document_id,
                source_file=c.source_file,
                chunk_index=c.chunk_index,
                content=c.content,
                start_position=c.start_position,
                end_position=c.end_position,
                classification=c.classification,
                department=c.department,
                embedding=tuple(vec),
            )
            for c, vec in zip(base_candidates, chunk_vecs)
        ]
        q_vecs_list = emb_service.embed([c.question for c in all_cases])
        q_vecs = {c.case_id: vec for c, vec in zip(all_cases, q_vecs_list)}

        rows.append(
            _evaluate_mode(
                f"Vector-only ({emb_service.model_name})",
                cases=all_cases,
                candidates=embedded_candidates,
                user=user,
                query_vectors=q_vecs,
                use_lexical=False,
                use_vector=True,
                use_reranker=False,
            )
        )
        rows.append(
            _evaluate_mode(
                f"Hybrid RRF ({emb_service.model_name} + Lexical)",
                cases=all_cases,
                candidates=embedded_candidates,
                user=user,
                query_vectors=q_vecs,
                use_lexical=True,
                use_vector=True,
                use_reranker=False,
            )
        )
        rows.append(
            _evaluate_mode(
                "Hybrid RRF + LexicalPhraseReranker",
                cases=all_cases,
                candidates=embedded_candidates,
                user=user,
                query_vectors=q_vecs,
                use_lexical=True,
                use_vector=True,
                use_reranker=True,
            )
        )
        stats = emb_service.get_stats()
        print(
            f"Embedding Telemetry: model={emb_service.model_name} dim={emb_service.expected_dimension} "
            f"hits={stats.cache_hits} misses={stats.cache_misses} est_tokens={stats.estimated_tokens} "
            f"est_cost_usd=${stats.estimated_cost_usd}"
        )
    except AIProviderError as exc:
        print(f"[WARN] Skipping live vector/hybrid benchmark ({exc}).")

    print("\nMode | Recall@3 | Precision@3 | MRR | NDCG@3 | Avg Latency (ms)")
    print("--- | --- | --- | --- | --- | ---")
    for r in rows:
        print(
            f"{r['mode']} | {r['recall@3']:.4f} | {r['precision@3']:.4f} | "
            f"{r['mrr']:.4f} | {r['ndcg@3']:.4f} | {r['avg_latency_ms']:.3f}"
        )


if __name__ == "__main__":
    main()
