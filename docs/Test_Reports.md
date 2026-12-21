# Test Reports (Kết quả kiểm thử xác minh thực tế)

| Bộ kiểm thử | Lệnh chạy | Kết quả thực tế | Trạng thái |
|---|---|---|---|
| **Full Pytest Suite (21 files)** | `python -m pytest -q` | **190 passed in 17.41s** (0 failed, 0 skipped) | `VERIFIED` |
| **AI / RAG / Evaluation Subset** | `python -m pytest tests/test_phase5_6_embedding_retrieval.py tests/test_phase7_8_security_and_grounded.py tests/test_phase9_10_eval_and_prod.py tests/test_evaluation_and_security_regression.py tests/test_rag_core.py tests/test_reranker_and_metrics.py -q` | **44 passed in 3.05s** | `VERIFIED` |
| **PostgreSQL FORCE RLS Isolation (Neon)** | `python scripts/verify_rls_isolation.py` | `FORCE_RLS_TABLES=22 \| OTHER_TENANT(docs=0, chunks=0, users=0, audits=0, convs=0, jobs=0) \| OWN_TENANT(docs=5, chunks=24) \| PASSED` | `VERIFIED` |
| **Live E2E (`Neon + pgvector + Gemini`)** | `POST /api/v1/rag/ask` (`use_db=true`, `top_k=3`) | `HTTP: 200 \| STATUS: verified \| RATIO: 1.0 \| CLAIMS: 4 \| REJECTED: 0` | `VERIFIED` |
| **Bilingual Retrieval Benchmark** | `python scripts/benchmark_retrieval_and_embeddings.py` | Hybrid RRF: `Recall@3=1.0`, `Precision@3=0.8788`, `MRR=1.0`, `NDCG@3=1.0` | `VERIFIED` |
| **Perf, Cost & Neon Query Plan** | `python scripts/benchmark_perf_and_cost.py` | Cache `11.373ms -> 0.043ms`, Neon `EXPLAIN ANALYZE` `1.309ms` | `VERIFIED` |
| **Production Hygiene & Regression Gate** | `python scripts/verify_production_readiness.py` | `PRODUCTION READINESS: ALL CHECKS PASSED` (`passed_gate: True`) | `VERIFIED` |
| **Alembic Migration SQL** | `alembic upgrade head --sql` & `downgrade 0006_rag_app_user_nobypassrls:base --sql` | `UP_OK=True DOWN_OK=True` | `VERIFIED` |
