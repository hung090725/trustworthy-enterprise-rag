# API Endpoint Inventory & Permission Map (Phase 7)

| Method | Endpoint | Auth (`AUTH_ENABLED=true`) | Quyền / Role | Tenant Isolation | File & Tests |
|---|---|---|---|---|---|
| `GET` | `/` | Public (Web Portal HTML) | — | UI permission-aware | `main.py`, `test_phase11_12_observability_and_ui.py` |
| `GET` | `/health` | Public | — | — | `main.py`, `test_api.py` |
| `GET` | `/health/ready` | Public | — | Checks DB + `pgvector` | `main.py`, `test_api.py` |
| `GET` | `/metrics` | Public | — | Aggregate counters (no PII) | `main.py`, `test_phase11_12_observability_and_ui.py` |
| `POST` | `/api/v1/auth/login` | Public (credentials) | Active user | Bound by `tenant_slug` + lockout guard | `auth_routes.py`, `test_security_and_db.py` |
| `POST` | `/api/v1/auth/refresh` | Refresh JWT | Valid unrevoked refresh token | Preserves JWT `tenant_id` | `auth_routes.py`, `test_security_and_db.py` |
| `POST` | `/api/v1/auth/logout` | Access JWT | Authenticated user | Revokes token & session | `auth_routes.py`, `test_security_and_db.py` |
| `GET` | `/api/v1/auth/sessions` | Access JWT | Authenticated user | Scoped to `user_id` | `auth_routes.py` |
| `POST` | `/api/v1/auth/password-reset/request` | Public (rate-limited) | Existing user | Tenant-bound | `auth_routes.py` |
| `POST` | `/api/v1/auth/password-reset/confirm` | Reset token | Token holder | Updates `hashed_password` | `auth_routes.py` |
| `POST` | `/api/v1/ingestion/documents` | JWT required | Write roles (`super_admin`, `org_admin`, `department_manager`, `employee`) | Enforced by `_enforce_ingestion_write_policy()` | `routes.py`, `test_api.py` |
| `POST` | `/api/v1/ingestion/file` | JWT required | Write roles | Enforced by `_enforce_ingestion_write_policy()` | `routes.py`, `test_phase4_ingestion.py` |
| `POST` | `/api/v1/ingestion/upload` | JWT required | Write roles | Enforced by `_enforce_ingestion_write_policy()` | `routes.py`, `test_api.py`, `test_security_and_db.py` |
| `POST` | `/api/v1/ingestion/text` | JWT required | Write roles | Enforced by `_enforce_ingestion_write_policy()` | `routes.py`, `test_api.py` |
| `DELETE` | `/api/v1/ingestion/documents/{document_id}` | JWT required | `super_admin`, `org_admin`, `admin`, `department_manager` | Tenant + `FORCE RLS` + soft delete | `routes.py`, `test_upgrades_office_and_rbac.py` |
| `POST` | `/api/v1/rag/verify-claims` | JWT required | Authenticated user | Inline verification | `rag/routes.py`, `test_rag_core.py`, `test_database_engineering.py` |
| `GET` | `/api/v1/rag/eval/summary` | JWT required | Authenticated user | Regression gate summary | `rag/routes.py`, `test_phase9_10_eval_and_prod.py`, `test_database_engineering.py` |
| `GET` | `/api/v1/rag/eval/history` | JWT required | Authenticated user | Local history runs | `rag/routes.py`, `test_database_engineering.py` |
| `GET` | `/api/v1/rag/demo-profiles` | Public (non-sensitive mock labels) | — | Non-sensitive demo metadata | `rag/routes.py` |
| `POST` | `/api/v1/rag/ask` | JWT required | Authenticated user | Pre-LLM RBAC + `FORCE RLS` | `rag/routes.py`, `test_rag_ask_api.py` |
| `GET` | `/api/v1/admin/documents` | JWT required | Authenticated user | Filtered by `can_access_document()` | `admin_routes.py`, `test_phase11_12_observability_and_ui.py` |
| `GET` | `/api/v1/admin/documents/{doc_id}` | JWT required | Authenticated user | `can_access_document()` + tenant match | `admin_routes.py` |
| `GET` | `/api/v1/admin/jobs` | JWT required | Authenticated user | Filtered by `tenant_id` | `admin_routes.py` |
| `GET` | `/api/v1/admin/users` | JWT required | `super_admin`, `org_admin`, `admin` | Filtered by `tenant_id` | `admin_routes.py`, `test_phase11_12_observability_and_ui.py` |
| `GET` | `/api/v1/admin/roles` | Public static matrix | — | Non-sensitive matrix | `admin_routes.py`, `test_phase11_12_observability_and_ui.py` |
| `POST` | `/api/v1/admin/organizations` | JWT required | `super_admin` only | Explicit tenant provisioning | `admin_routes.py`, `test_security_and_db.py` |
| `GET` | `/api/v1/admin/organizations` | JWT required | Authenticated user | Current user's tenant only | `admin_routes.py` |
| `GET` | `/api/v1/admin/audit-logs` | JWT required | `super_admin`, `org_admin`, `admin`, `auditor` | Filtered by `tenant_id` | `admin_routes.py`, `test_phase11_12_observability_and_ui.py` |
| `GET` | `/api/v1/admin/settings` | JWT required | `super_admin`, `org_admin`, `admin` | Redacts all secrets | `admin_routes.py`, `test_phase11_12_observability_and_ui.py` |
