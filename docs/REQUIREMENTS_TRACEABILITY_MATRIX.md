# Requirements Traceability Matrix (RTM)

| Req ID | Requirement | Implementing Files | Verification Evidence | Status |
|---|---|---|---|---|
| **REQ-01** | PostgreSQL + `pgvector` unified storage (23 tables, 6 migrations) | `app/db/models.py`, `alembic/versions/0001`–`0006` | `test_database_engineering.py`, live Neon `0006` | `VERIFIED` |
| **REQ-02** | Strict Multi-tenant Isolation & `FORCE ROW LEVEL SECURITY` | `app/core/security.py`, `app/db/session.py`, `0005`, `0006` | `scripts/verify_rls_isolation.py` (`OTHER_TENANT=0`) | `VERIFIED` |
| **REQ-03** | Multi-format Hardened Ingestion (`.txt/.md/.html/.csv/.pdf/.docx/.xlsx`) | `app/ingestion/*`, `app/api/routes.py` | `test_phase4_ingestion.py`, `test_api.py` | `VERIFIED` |
| **REQ-04** | Swappable Embedding & LLM Providers (768d, batch, cache, cost, retry) | `app/ai/*`, `app/core/resilience.py` | `test_gemini_provider.py`, `test_phase5_6_embedding_retrieval.py` | `VERIFIED` |
| **REQ-05** | Hybrid Retrieval (`pgvector` + FTS `tsvector` + `pg_trgm` + VI accent fold) | `app/retrieval/*`, `app/db/repository.py`, `app/rag/service.py` | `benchmark_retrieval_and_embeddings.py`, live Neon E2E | `VERIFIED` |
| **REQ-06** | Evidence-first Answering, Citation Verification & Abstention | `app/rag/evidence_first.py`, `app/rag/routes.py` | `test_rag_core.py`, `test_rag_ask_api.py`, `test_phase7_8_*` | `VERIFIED` |
| **REQ-07** | Auth Lifecycle (JWT Access/Refresh, Rotation, Revocation, Lockout, Reset) | `app/core/security.py`, `app/api/auth_routes.py` | `test_phase7_8_security_and_grounded.py` | `VERIFIED` |
| **REQ-08** | 29-Metric Evaluation Engine & Degradation Dashboard | `app/evaluation/*`, `data/eval/*` | `test_phase9_10_eval_and_prod.py`, `verify_production_readiness.py` | `VERIFIED` |
| **REQ-09** | Observability, Circuit Breaker, Correlation ID & 15-Screen Web Portal | `main.py`, `app/core/metrics.py`, `app/core/logging_config.py`, `app/static/index.html`, `app/api/admin_routes.py` | `test_phase11_12_observability_and_ui.py` | `VERIFIED` |
| **REQ-10** | DevOps, CI CVE Blocking, 4-Env Guards & OOM/FD Reliability | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`, `app/core/config.py` | `test_phase13_14_devops_and_perf.py` (`181/181` PASS) | `VERIFIED` |
