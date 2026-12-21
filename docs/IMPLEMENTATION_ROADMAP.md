# Implementation Roadmap (Current State & Future Hardening)

## Completed Phases (Verified on `main`)
- **Phase 0 – Discovery & Baseline**: Complete codebase inventory, risk register, traceability matrix (`VERIFIED`).
- **Phase 1–2 – Architecture & Modular Monolith**: 20-component architecture, `CircuitBreaker`, `MetricsCollector`, `LexicalPhraseReranker` (`VERIFIED`).
- **Phase 3 – Database Engineering**: 23 normalized tables, 6 Alembic migrations (`0001`→`0006`) live on Neon PostgreSQL 16 + `pgvector` + `FORCE ROW LEVEL SECURITY` + `rag_app_user` (`NOBYPASSRLS`) (`VERIFIED`).
- **Phase 4 – Document Ingestion**: 12-step pipeline, magic-byte/zip-bomb/zip-slip guards, 7 formats (`.txt/.md/.html/.csv/.pdf/.docx/.xlsx`), `fixed`/`recursive`/`structure_aware` chunking (`VERIFIED`).
- **Phase 5–6 – Embedding & Retrieval**: `EmbeddingService` (batch/cache/rate-limit/API+infra cost/re-embed), `O(1)` RAM PostgreSQL `hybrid_search_pgvector()` pushdown, Vietnamese accent folding (`VERIFIED`).
- **Phase 7–8 – Grounded RAG & Security**: Evidence-first citation verification, Direct/Indirect PI guard, contradiction detection, Access/Refresh JWT rotation, lockout, PII masking, SSRF guard (`VERIFIED`).
- **Phase 9–12 – Evaluation, QA, Observability & UX**: 29-metric Evaluation Engine, 181 Pytest tests, Load Test, PII-safe JSON logging, 15-screen Web Portal (`VERIFIED`).
- **Phase 13–15 – DevOps, Cost & Handover**: 4-env strict guards, CI blocking (`pip-audit` + Trivy `exit-code: "1"`), `mem_limit: 1g`, complete handover docs (`VERIFIED`).

## Optional Next-Stage Production Enhancements (Post-Handover)
1. **Distributed State (TD-01)**: Move `TokenRevocationStore`, `SessionRegistry`, `ApiRateLimiter` to Redis for multi-replica horizontal scaling.
2. **Container & Backup Verification on Staging (TD-06)**: Execute `docker compose --profile app up --build` and live `backup_postgres.ps1`/`restore_postgres.ps1` verification on Linux/Docker staging host.
3. **Async Ingestion & OCR (TD-03)**: Add background worker queue and OCR if large scanned PDFs are introduced.
