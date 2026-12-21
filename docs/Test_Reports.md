# Test Reports (Kết quả kiểm thử xác minh thực tế)

| Bộ kiểm thử | Lệnh chạy | Kết quả thực tế |
|---|---|---|
| **Full Pytest Suite (7 tầng)** | `python -m pytest -q` | **181 passed** (0 failed, 0 skipped) |
| **PostgreSQL FORCE RLS Isolation (Neon)** | `python scripts/verify_rls_isolation.py` | `FORCE_RLS_TABLES=22 \| OTHER_TENANT(docs=0, chunks=0) \| OWN_TENANT(docs=5, chunks=24) \| PASSED` |
| **Live E2E (`Neon + pgvector + Gemini`)** | `POST /api/v1/rag/ask` (`use_db=true`) | `STATUS: 200 \| RAG_STATUS: verified \| SOURCE: postgresql_pgvector \| RATIO: 1.0` |
| **Concurrent Load Test** | `python scripts/run_load_test.py` | `concurrent_upload`: 42.17 rps (0 err) · `concurrent_search`: 67.20 rps (0 err) · `concurrent_api_health`: 110.17 rps (0 err) |
| **Production Hygiene & Regression Gate** | `python scripts/verify_production_readiness.py` | `PRODUCTION READINESS: ALL CHECKS PASSED` |
| **Alembic Migration SQL** | `alembic upgrade head --sql` & `downgrade 0006:base --sql` | Exit code `0` (render SQL hợp lệ toàn bộ 6 migrations) |
