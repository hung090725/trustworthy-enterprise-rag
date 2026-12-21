# Bản đồ Module Hệ Thống (Module Map)

> Phản ánh chính xác cấu trúc mã nguồn đang chạy trên nhánh `main`.

## 1. Ứng dụng cốt lõi (`main.py` & `app/`)

| Thành phần | Tệp | Trách nhiệm chính |
|---|---|---|
| **Gateway & Middleware** | `main.py` | FastAPI app, `X-Request-ID` & `X-Correlation-ID`, Security headers, CORS (`GET/POST/DELETE/OPTIONS`), Global 10MB & Rate limit, `/health`, `/health/ready`, `/metrics` |
| **Config & Exceptions** | `app/core/config.py`, `app/core/exceptions.py` | Đọc `.env`, validate fail-fast 4 môi trường (`staging`/`production` bắt buộc `AUTH_ENABLED=true`), ánh xạ HTTP status codes |
| **Security & PII** | `app/core/security.py`, `app/core/pii.py` | `scrypt`, Access/Refresh JWT rotation, `TokenRevocationStore`, `SessionRegistry`, `PasswordResetStore`, `LoginProtectionGuard`, `ApiRateLimiter`, RBAC `can_access_document()`, `validate_external_url()` (SSRF), `mask_pii()` |
| **Reliability & Logs** | `app/core/resilience.py`, `app/core/metrics.py`, `app/core/logging_config.py` | `CircuitBreaker` (`CLOSED/OPEN/HALF_OPEN`), `MetricsCollector`, `PiiRedactingJsonFormatter` |
| **Database & Repo** | `app/db/models.py`, `app/db/session.py`, `app/db/repository.py`, `app/db/vector_utils.py` | 23 bảng ORM, connection pool, `set_tenant_context()` (`SET LOCAL ROLE rag_app_user`) & `reset_tenant_context()`, `DocumentRepository`, `validate_vector_payload()` |
| **Document Ingestion** | `app/ingestion/security_scan.py`, `loader.py`, `cleaner.py`, `chunker.py`, `pipeline.py` | Magic bytes, zip-bomb/zip-slip, 7 parsers (`.txt/.md/.html/.csv/.pdf/.docx/.xlsx`), NFC cleaner, `fixed`/`recursive`/`structure_aware` chunking |
| **AI & Embeddings** | `app/ai/ollama_client.py`, `gemini_client.py`, `factory.py`, `embedding_service.py` | `EmbeddingProvider` & `LLMProvider`, retry/backoff, `EmbeddingService` (batch/cache/rate-limit/API+infra cost), `reembed_tenant_chunks()` |
| **Retrieval & Rerank** | `app/retrieval/hybrid.py`, `app/retrieval/reranker.py` | Vector Cosine + FTS `tsvector` + `pg_trgm` + `strip_vietnamese_accents()`, pre-filter RBAC/tenant, `LexicalPhraseReranker` |
| **RAG & Verification** | `app/rag/evidence_first.py`, `service.py`, `routes.py`, `schemas.py` | Context token budget, `<untrusted_document_evidence>`, PI guard, exact quote span verification, contradiction detection, abstention |
| **Evaluation** | `app/evaluation/metrics.py`, `groundedness.py`, `engine.py`, `dashboard.py`, `regression.py` | 29 chỉ số Retrieval/Answer/Performance/Security, 8-category dataset, run history & degradation detection |
| **API & Web Portal** | `app/api/routes.py`, `auth_routes.py`, `admin_routes.py`, `schemas.py`, `app/static/index.html` | Endpoints Ingestion/Auth/Admin & giao diện Web Portal 15 màn hình + Session Chat History |

## 2. Database Migrations, Scripts & Tests

- **Migrations (`alembic/versions/`)**: `0001_initial_pgvector_schema` → `0002_enterprise_schema_expansion` → `0003_vector_indexes_and_rls` → `0004_fts_tsvector_gin` → `0005_complete_rls_and_force` → `0006_rag_app_user_nobypassrls`.
- **Scripts (`scripts/`)**: `verify_rls_isolation.py`, `verify_production_readiness.py`, `benchmark_retrieval_and_embeddings.py`, `benchmark_perf_and_cost.py`, `run_load_test.py`, `backup_postgres.ps1`, `restore_postgres.ps1`.
- **Tests (`tests/`)**: `181` test cases bao phủ Unit, Integration, Security, E2E, Edge Cases, Property-Based, Load & DevOps.
