# Module Inventory — Complete Codebase Breakdown

Every active module in `app/` and `main.py` documented with all 10 required engineering dimensions.

---

## 1. Gateway & API Layer (`main.py`, `app/api/*`)

- **Purpose**: HTTP entrypoint, correlation/security middleware, Auth lifecycle, Ingestion APIs, and Permission-aware Admin APIs.
- **Inputs**: HTTP requests (JSON, multipart/form-data, Bearer JWT, `X-Request-ID`, `X-Correlation-ID`).
- **Outputs**: Standardized JSON (`IngestResponse`, `TokenPairResponse`, `ErrorResponse`, `HealthResponse`, HTML portal).
- **Dependencies**: `fastapi`, `pydantic`, `app.core.*`, `app.db.*`, `app.ingestion.*`, `app.rag.service`.
- **Business Responsibility**: Enforce authentication, RBAC, request size limits, rate limits, and safe error serialization.
- **Current Implementation**: `VERIFIED` (`main.py`, `routes.py`, `auth_routes.py`, `admin_routes.py`, `schemas.py`).
- **Test Coverage**: `test_api.py`, `test_phase7_8_security_and_grounded.py`, `test_phase11_12_observability_and_ui.py` (`VERIFIED`).
- **Security Risks**: Multi-worker rate limiter state is process-local.
- **Known Limitations**: No external SMTP integration in `auth_routes.py` password-reset request.
- **Required Improvements**: Optional Redis backing for `ApiRateLimiter` when scaling horizontally.

## 2. Core Security, Config, Resilience & Observability (`app/core/*`)

- **Purpose**: Configuration validation, `scrypt` + JWT auth, RBAC, PII masking, SSRF guard, Circuit Breaker, Metrics, JSON logging.
- **Inputs**: Environment variables, raw passwords, JWT strings, URLs, log records.
- **Outputs**: `Settings`, `AuthenticatedUser`, sanitized logs, `MetricsCollector.snapshot()`, `CircuitBreakerSnapshot`.
- **Dependencies**: `PyJWT`, `dotenv`, stdlib (`hashlib`, `hmac`, `ipaddress`, `socket`, `logging`).
- **Business Responsibility**: Fail-fast startup validation, identity verification, tenant/document authorization, secret redaction.
- **Current Implementation**: `VERIFIED` (`config.py`, `exceptions.py`, `security.py`, `pii.py`, `resilience.py`, `metrics.py`, `logging_config.py`).
- **Test Coverage**: `test_security_and_db.py`, `test_phase7_8_security_and_grounded.py`, `test_phase11_12_observability_and_ui.py` (`VERIFIED`).
- **Security Risks**: `TokenRevocationStore` & `SessionRegistry` reset on process restart (`PARTIALLY IMPLEMENTED` persistence).
- **Known Limitations**: `process_rss_mb` reads `/proc/self/status` (returns `None` on Windows).
- **Required Improvements**: Persist `jti` revocations to PostgreSQL/Redis for multi-instance deployments.

## 3. Database & Tenant Repository (`app/db/*`, `alembic/*`)

- **Purpose**: PostgreSQL 16 + `pgvector` schema, connection pooling, RLS context binding, and tenant-scoped data access.
- **Inputs**: `DATABASE_URL`, `AuthenticatedUser`, `IngestionResult`, embedding vectors, SQL migrations.
- **Outputs**: ORM models (23 tables), `EvidenceCandidate` lists, hybrid SQL rows, `AuditLog` entries.
- **Dependencies**: `sqlalchemy`, `alembic`, `psycopg[binary]`, `pgvector`.
- **Business Responsibility**: Enforce ACID transactions, vector dimension checks, `FORCE ROW LEVEL SECURITY` (`rag_app_user`), and zero cross-tenant leakage.
- **Current Implementation**: `VERIFIED` (6 migrations `0001`→`0006` applied on Neon).
- **Test Coverage**: `test_database_engineering.py`, `test_repository.py`, `scripts/verify_rls_isolation.py` (`VERIFIED`).
- **Security Risks**: Owner role bypasses RLS unless `SET LOCAL ROLE rag_app_user` is executed or connection uses non-owner role.
- **Known Limitations**: `user_roles` & `role_permissions` tables are schema-ready but runtime RBAC reads `User.role`.
- **Required Improvements**: Provision dedicated `rag_app_user` connection string in production `.env` and join `role_permissions` if fine-grained permissions are required.

## 4. Document Ingestion & Security Scanning (`app/ingestion/*`)

- **Purpose**: Secure multi-format parsing, Vietnamese Unicode normalization, and configurable chunking.
- **Inputs**: Uploaded bytes or safe `DATA_DIR` file paths (`.txt`, `.md`, `.html`, `.csv`, `.pdf`, `.docx`, `.xlsx`).
- **Outputs**: `LoadedDocument`, `TextChunk` / `StructuredChunk`, `IngestionResult`.
- **Dependencies**: `pypdf`, `python-docx`, `openpyxl`, stdlib (`zipfile`, `html.parser`, `csv`, `unicodedata`).
- **Business Responsibility**: Block disguised executables, zip bombs, zip-slip, oversized files (`413`), and preserve provenance offsets.
- **Current Implementation**: `VERIFIED` (`security_scan.py`, `loader.py`, `cleaner.py`, `chunker.py`, `pipeline.py`).
- **Test Coverage**: `test_loader.py`, `test_cleaner.py`, `test_chunker.py`, `test_phase4_ingestion.py` (`VERIFIED`).
- **Security Risks**: CPU-bound synchronous parsing for very large valid PDFs (mitigated by 200-page & 5MB caps).
- **Known Limitations**: No OCR for image-only PDFs; no semantic embedding-based chunker.
- **Required Improvements**: Offload batch ingestion to async worker queue if file limits increase.

## 5. AI Providers & Embedding Engineering (`app/ai/*`)

- **Purpose**: Swappable `EmbeddingProvider` & `LLMProvider` adapters (`GeminiClient`, `OllamaClient`) + `EmbeddingService`.
- **Inputs**: Text batches, prompts, `Settings` (`AI_PROVIDER`, `EMBEDDING_DIMENSION=768`).
- **Outputs**: Validated 768d float vectors, JSON claim completions, `EmbeddingBatchResult`, `ReembeddingReport`.
- **Dependencies**: `google-genai`, `httpx`, `app.core.config`, `app.db.models`.
- **Business Responsibility**: Batching, LRU caching, RPM rate limiting, API+infra cost accounting, dimension checks, retry/backoff, and re-embedding.
- **Current Implementation**: `VERIFIED` (`ollama_client.py`, `gemini_client.py`, `factory.py`, `embedding_service.py`).
- **Test Coverage**: `test_gemini_provider.py`, `test_rag_core.py`, `test_phase5_6_embedding_retrieval.py` (`VERIFIED`).
- **Security Risks**: Free Tier quota exhaustion (`429`) under heavy load (mitigated by cache, limiter, retry, and `CircuitBreaker`).
- **Known Limitations**: Cost model uses configurable static/env pricing rules rather than live billing API.
- **Required Improvements**: Add async batch queue for re-embedding >10k chunks.

## 6. Enterprise Retrieval & Reranking (`app/retrieval/*`)

- **Purpose**: Tenant/RBAC-filtered Hybrid Search combining `pgvector` Cosine + PostgreSQL FTS (`tsvector` GIN) + `pg_trgm` + Vietnamese accent folding.
- **Inputs**: `AuthenticatedUser`, query string, optional 768d query vector, metadata filters.
- **Outputs**: Ordered `list[RetrievedEvidence]` with `vector_score`, `lexical_score`, `rrf_score`, `rank`.
- **Dependencies**: `app.core.security`, `app.db.repository`.
- **Business Responsibility**: Guarantee unauthorized documents never enter ranking or LLM context; push vector/FTS scoring to PostgreSQL (`O(1)` Python RAM).
- **Current Implementation**: `VERIFIED` (`hybrid.py`, `reranker.py`).
- **Test Coverage**: `test_phase5_6_embedding_retrieval.py`, `test_reranker_and_metrics.py`, `scripts/benchmark_retrieval_and_embeddings.py` (`VERIFIED`).
- **Security Risks**: None identified in pre-filtering path.
- **Known Limitations**: `LexicalPhraseReranker` is deterministic phrase/bigram boosting, not a neural Cross-Encoder.
- **Required Improvements**: Benchmark neural Cross-Encoder on GPU/API if multi-paragraph ranking precision needs further uplift.

## 7. Grounded RAG & Citation Verification (`app/rag/*`)

- **Purpose**: Evidence-first Answering, indirect/direct prompt injection defense, contradiction detection, and verbatim citation span verification.
- **Inputs**: User question, `AuthenticatedUser`, authorized `EvidenceCandidate` list, `LLMProvider`.
- **Outputs**: `EvidenceFirstResult` / `AskResponse` (`verified` | `partially_verified` | `insufficient_evidence`).
- **Dependencies**: `app.ai.*`, `app.retrieval.*`, `app.core.resilience`, `app.core.pii`.
- **Business Responsibility**: Prevent hallucinated citations, block untrusted document instructions, detect numeric/polarity conflicts, and abstain cleanly.
- **Current Implementation**: `VERIFIED` (`evidence_first.py`, `service.py`, `routes.py`, `schemas.py`).
- **Test Coverage**: `test_rag_core.py`, `test_rag_ask_api.py`, `test_phase7_8_security_and_grounded.py` (`VERIFIED`).
- **Security Risks**: Subtle semantic paraphrases without verbatim quotes are rejected (safe fail-closed trade-off).
- **Known Limitations**: Multi-hop reasoning across >3 documents is bounded by `max_context_tokens=2500`.
- **Required Improvements**: Optionally persist UI chat history to PostgreSQL `conversations`/`messages` tables via `/ask`.

## 8. Evaluation Engine & Dashboard (`app/evaluation/*`)

- **Purpose**: Quantitative 29-metric evaluation (Retrieval, Answer, Performance, Security), run history, and degradation detection.
- **Inputs**: `abc_corp_golden_qa.json` (10 cases), `enterprise_eval_dataset.json` (8 categories), corpus candidates.
- **Outputs**: `FullEvaluationReport`, `RegressionSummary`, `StoredEvaluationRun`, degradation alerts.
- **Dependencies**: `app.rag.*`, `app.retrieval.*`, `app.ai.embedding_service`.
- **Business Responsibility**: Enforce objective quality gates before release and track regressions across versions.
- **Current Implementation**: `VERIFIED` (`metrics.py`, `groundedness.py`, `engine.py`, `dashboard.py`, `regression.py`).
- **Test Coverage**: `test_evaluation_and_security_regression.py`, `test_phase9_10_eval_and_prod.py` (`VERIFIED`).
- **Security Risks**: None (uses synthetic datasets only).
- **Known Limitations**: Evaluation runs are stored as JSON in `data/eval/history/` rather than queried from `evaluation_runs` SQL table by default.
- **Required Improvements**: Add optional `--persist-db` flag to write `EvaluationRun` rows to PostgreSQL.

## 9. Frontend Web Portal (`app/static/index.html`)

- **Purpose**: 15-screen responsive Enterprise Portal for Chat, Search, Citations, Upload, Document Management, Jobs, Observability, Evaluation, Users/Roles/Orgs, Audit Logs, Settings, and Login.
- **Inputs**: User interactions, JWT or Demo RBAC headers.
- **Outputs**: Interactive DOM views with loading/empty/error states and session chat history.
- **Dependencies**: Native HTML5/CSS3/Fetch API -> FastAPI backend endpoints.
- **Business Responsibility**: Provide clear UX without relying on frontend checks for security.
- **Current Implementation**: `VERIFIED` (`app/static/index.html`).
- **Test Coverage**: `test_api.py`, `test_phase11_12_observability_and_ui.py` (`VERIFIED`).
- **Security Risks**: Uses `innerHTML` for controlled backend responses; production deployments should keep CSP strict.
- **Known Limitations**: Chat history in UI is session-scoped in browser memory.
- **Required Improvements**: Add dedicated E2E Playwright browser test in CI if headless browser is added.
