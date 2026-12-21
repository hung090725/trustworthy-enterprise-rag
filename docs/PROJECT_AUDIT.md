# Project Audit — Phase 0 Discovery & Baseline

> **Project:** Trustworthy Enterprise Knowledge AI Platform  
> **Baseline Commit:** `cd1d696` (`main`) · **Python:** `3.11.9` · **Database:** Neon PostgreSQL 16 + `pgvector`  
> **Baseline Verification (Observed):**  
> - `python -m pytest -q` → **`181 passed in 6.90s`** (`VERIFIED`)  
> - `python scripts/verify_production_readiness.py` → **`PRODUCTION READINESS: ALL CHECKS PASSED`** (`VERIFIED`)  
> - `python scripts/verify_rls_isolation.py` → **`FORCE_RLS_TABLES=22 | OTHER_TENANT(docs=0, chunks=0) | OWN_TENANT(docs=5, chunks=24) | PASSED`** (`VERIFIED`)  
> - `POST /api/v1/rag/ask` (`use_db=true` on Neon + Gemini) → **`STATUS: 200 | RAG_STATUS: verified | RATIO: 1.0`** (`VERIFIED`)

---

## 1. Repository Inventory Summary

| Layer | Count | Status Label | Notes |
|---|---:|---|---|
| **Application Source (`main.py`, `app/`)** | 43 files | `VERIFIED` | Modular Monolith: `core`, `db`, `ingestion`, `ai`, `retrieval`, `rag`, `evaluation`, `api`, `static/index.html` |
| **Database Models & Migrations (`alembic/`)** | 23 tables, 6 migrations | `VERIFIED` | `0001`→`0006` applied on Neon; 22 tables `FORCE ROW LEVEL SECURITY` + `rag_app_user` (`NOBYPASSRLS`) |
| **Test Suites (`tests/`)** | 20 files, 181 tests | `VERIFIED` | Covers Unit, Integration, Security, E2E, Edge, Property-Based, Load, DevOps |
| **Scripts (`scripts/`)** | 7 scripts | `PARTIALLY IMPLEMENTED` | `verify_rls_isolation.py`, `verify_production_readiness.py`, `run_load_test.py`, benchmarks `VERIFIED`; `backup_postgres.ps1`/`restore_postgres.ps1` `BLOCKED` locally (`pg_dump` not installed) |
| **Docker & CI/CD (`Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`)** | 3 files | `PARTIALLY IMPLEMENTED` | CI syntax & blocking gates (`pip-audit`, Trivy `exit-code: "1"`) configured; local `docker build` `BLOCKED` (no Docker Desktop on host) |
| **Datasets (`data/`)** | 5 docs + 2 eval sets | `VERIFIED` | Synthetic ABC Corporation data + 8-category evaluation dataset |

---

## 2. Gap & Duplication Analysis

- **No duplicated active runtime logic**: Old Week 1–2 reports are isolated in `reports/week_01/`, `reports/week_02/`, `docs/week1_*`, `docs/week2/`.
- **Identified Partially Implemented / Deferred Items**:
  1. `TokenRevocationStore`, `SessionRegistry`, `PasswordResetStore`, `LoginProtectionGuard`, `ApiRateLimiter`, `MetricsCollector` use process-local in-memory structures (`PARTIALLY IMPLEMENTED` for multi-worker distributed deployment).
  2. `user_roles` & `role_permissions` tables exist in PostgreSQL (`IMPLEMENTED` in schema), while runtime RBAC evaluates `User.role` (`PARTIALLY IMPLEMENTED`).
  3. Synchronous upload processing inside HTTP request (`IMPLEMENTED` with 64KB streaming & 5MB cap; async background queue `NOT IMPLEMENTED`).
  4. `PdfDocumentLoader` parses text-layer PDFs only; OCR for scanned PDFs is `NOT IMPLEMENTED`.
  5. Semantic embedding-similarity chunking is `NOT IMPLEMENTED` (`fixed`, `recursive`, `structure_aware` are `VERIFIED`).
  6. Password reset token generation/consumption is `VERIFIED`; external SMTP email delivery is `NOT IMPLEMENTED`.
  7. Local `docker build` and `pg_dump`/`pg_restore` execution on this Windows workstation are `BLOCKED` due to missing Docker Desktop & PostgreSQL client CLI.
