# Project Risk Register

| Risk ID | Category | Severity | Risk Description | Mitigation / Control Status | Residual Risk |
|---|---|---|---|---|---|
| **R-01** | Security | **Critical** | Cross-tenant data exposure via DB owner `BYPASSRLS` or missing `WHERE` clause | `0005` (`FORCE RLS` on 22 tables) + `0006` (`rag_app_user` `NOBYPASSRLS`) + `SET LOCAL ROLE rag_app_user` (`VERIFIED` on Neon) | Low (ensure production `.env` uses non-owner role) |
| **R-02** | Security | **Critical** | Unauthorized document upload or auto-provisioning rogue tenants | `Depends(resolve_request_user)` + `_enforce_ingestion_write_policy()` + JWT `tenant_id` binding (`VERIFIED`) | Low |
| **R-03** | AI Security | **High** | Prompt injection or hallucinated citations | `<untrusted_document_evidence>` + `contains_prompt_injection()` + exact verbatim span check (`VERIFIED`) | Medium (novel zero-day jailbreaks require ongoing eval monitoring) |
| **R-04** | Reliability | **High** | Process OOM Kill (Exit 137) or Swap Thrashing on large vector corpus | Pushed hybrid search to PostgreSQL (`O(1)` Python RAM), `mem_limit: 1g` in Docker Compose, `process_rss_mb` metric (`VERIFIED`) | Low |
| **R-05** | Reliability | **Medium** | File Descriptor exhaustion (`Too many open files`) | `@lru_cache` AI client pools, `try/finally` close on XLSX & `UploadFile`, SQLAlchemy connection pool (`VERIFIED`) | Low |
| **R-06** | Operations | **Medium** | Multi-worker deployment loses in-memory JWT revocations/rate limits | Documented in `TD-01` & `Known_Limitations.md` (`PARTIALLY IMPLEMENTED`) | Medium if scaled >1 worker without Redis |
| **R-07** | Operations | **Medium** | `pg_dump` / Docker Compose not executed on local Windows dev machine | Configured in `docker-compose.yml`, `ci.yml`, `scripts/*_postgres.ps1`; verified on CI (`BLOCKED` locally) | Medium until first staging run |
