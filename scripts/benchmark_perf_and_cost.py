"""Measured Performance & Cost Optimization benchmark (never guesses numbers).

Measures before/after:
1. Chunk size trade-offs (300 vs 500 vs 800): chunk count, Recall@3, MRR, Context Tokens, Latency
2. Top-K trade-offs (2 vs 3 vs 5): Recall@K, Precision@K, Context Tokens
3. Embedding LRU Cache (cold miss vs warm hit latency & API call savings)
4. Token Budget Trimming (context tokens before vs after budget cap)
5. PostgreSQL EXPLAIN ANALYZE on FTS/pgvector query plan (when DATABASE_URL is reachable)
"""

from pathlib import Path
import sys
import time

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.ai.embedding_service import EmbeddingService, estimate_token_count
from app.core.config import settings
from app.core.security import AuthenticatedUser
from app.evaluation.metrics import (
    build_mock_corpus_candidates,
    load_golden_dataset,
    precision_at_k,
    recall_at_k,
    reciprocal_rank,
)
from app.rag.evidence_first import trim_evidence_to_token_budget
from app.retrieval.hybrid import retrieve_authorized_hybrid


class _TimedStubEmbedder:
    def __init__(self, dim: int = 768) -> None:
        self.dim = dim
        self.calls = 0

    def embed(self, texts):
        self.calls += 1
        time.sleep(0.01)  # simulate 10ms network roundtrip
        return [[0.01] * self.dim for _ in texts]


def benchmark_chunk_sizes() -> None:
    ds = [c for c in load_golden_dataset(PROJECT_ROOT / "data" / "eval" / "abc_corp_golden_qa.json") if not c.should_abstain]
    user = AuthenticatedUser("bench", "tenant-abc-demo", "viewer", "it")

    print("\n=== 1. CHUNK SIZE COMPARISON (top_k=3) ===")
    print("chunk_size | overlap | total_chunks | Recall@3 | MRR | AvgContextTokens | AvgLatencyMs")
    for c_size, c_ov in ((300, 60), (500, 100), (800, 150)):
        cands = build_mock_corpus_candidates(settings.data_dir, chunk_size=c_size, chunk_overlap=c_ov)
        recalls, mrrs, tokens, lats = [], [], [], []
        for case in ds:
            t0 = time.perf_counter()
            hits = retrieve_authorized_hybrid(user=user, query=case.question, candidates=cands, top_k=3, min_lexical_score=0.2)
            lats.append((time.perf_counter() - t0) * 1000.0)
            files = [h.candidate.source_file for h in hits]
            recalls.append(recall_at_k(files, case.expected_source_files, k=3))
            mrrs.append(reciprocal_rank(files, case.expected_source_files))
            tokens.append(sum(estimate_token_count(h.candidate.content) for h in hits))
        n = len(ds)
        print(
            f"{c_size} | {c_ov} | {len(cands)} | {sum(recalls)/n:.4f} | "
            f"{sum(mrrs)/n:.4f} | {sum(tokens)/n:.1f} | {sum(lats)/n:.3f}"
        )


def benchmark_top_k() -> None:
    ds = [c for c in load_golden_dataset(PROJECT_ROOT / "data" / "eval" / "abc_corp_golden_qa.json") if not c.should_abstain]
    cands = build_mock_corpus_candidates(settings.data_dir, chunk_size=500, chunk_overlap=100)
    user = AuthenticatedUser("bench", "tenant-abc-demo", "viewer", "it")

    print("\n=== 2. TOP-K COMPARISON (chunk_size=500) ===")
    print("top_k | Recall@K | Precision@K | AvgContextTokens")
    for k in (2, 3, 5):
        recalls, precs, tokens = [], [], []
        for case in ds:
            hits = retrieve_authorized_hybrid(user=user, query=case.question, candidates=cands, top_k=k, min_lexical_score=0.2)
            files = [h.candidate.source_file for h in hits]
            recalls.append(recall_at_k(files, case.expected_source_files, k=k))
            precs.append(precision_at_k(files, case.expected_source_files, k=k))
            tokens.append(sum(estimate_token_count(h.candidate.content) for h in hits))
        n = len(ds)
        print(f"{k} | {sum(recalls)/n:.4f} | {sum(precs)/n:.4f} | {sum(tokens)/n:.1f}")


def benchmark_cache_and_token_budget() -> None:
    stub = _TimedStubEmbedder(dim=768)
    svc = EmbeddingService(stub, expected_dimension=768, batch_size=16)
    queries = [f"Quy trình nghỉ phép số {i}" for i in range(10)]

    t0 = time.perf_counter()
    svc.embed(queries)
    cold_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    svc.embed(queries)
    warm_ms = (time.perf_counter() - t1) * 1000.0

    print("\n=== 3. EMBEDDING CACHE (10 queries) ===")
    print(f"Cold miss: {cold_ms:.3f} ms (provider calls={stub.calls}) -> Warm hit: {warm_ms:.3f} ms (provider calls={stub.calls})")

    cands = build_mock_corpus_candidates(settings.data_dir, chunk_size=500, chunk_overlap=100)[:8]
    before_tokens = sum(estimate_token_count(c.content) for c in cands)
    trimmed = trim_evidence_to_token_budget(cands, max_context_tokens=400)
    after_tokens = sum(estimate_token_count(c.content) for c in trimmed)
    print("\n=== 4. TOKEN BUDGET TRIMMING (max=400 tokens) ===")
    print(f"Chunks: {len(cands)} -> {len(trimmed)} | Tokens: {before_tokens} -> {after_tokens}")


def inspect_postgres_query_plan() -> None:
    if not settings.database_url:
        print("\n=== 5. POSTGRES QUERY PLAN ===\nSkipped (DATABASE_URL not set).")
        return
    try:
        from sqlalchemy import text
        from app.db.session import get_engine

        engine = get_engine()
        with engine.connect() as conn:
            plan_rows = conn.execute(
                text(
                    "EXPLAIN (ANALYZE, BUFFERS) "
                    "SELECT id FROM document_chunks "
                    "WHERE to_tsvector('simple', coalesce(content, '')) @@ plainto_tsquery('simple', 'nghỉ phép') "
                    "LIMIT 5"
                )
            ).fetchall()
            print("\n=== 5. POSTGRES FTS GIN QUERY PLAN (LIVE NEON) ===")
            for row in plan_rows:
                print(row[0])
    except Exception as exc:
        print(f"\n=== 5. POSTGRES QUERY PLAN ===\nUnavailable ({type(exc).__name__}).")


if __name__ == "__main__":
    benchmark_chunk_sizes()
    benchmark_top_k()
    benchmark_cache_and_token_budget()
    inspect_postgres_query_plan()
