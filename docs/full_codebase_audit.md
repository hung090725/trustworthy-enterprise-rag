# Báo cáo Kiểm toán Codebase Hiện Hành (Synchronized Audit)

> **Dự án:** Trustworthy Enterprise AI Knowledge Intelligence Platform  
> **Trạng thái kiểm chứng:** `python -m pytest -q` → **`181 passed`** · **Alembic `0006_rag_app_user_nobypassrls` (head)** trên Neon PostgreSQL  
> **Phạm vi:** Phản ánh đúng mã nguồn hiện hành trên nhánh `main` (tách biệt hoàn toàn với hồ sơ lịch sử Tuần 1–2 tại `reports/week_01/`, `reports/week_02/`).

---

## 1. Môi trường & Dependencies đã xác minh
- **Python Runtime**: `Python 3.11.9`
- **Dependencies (`requirements.txt`)**: `fastapi==0.163.2`, `uvicorn==0.54.0`, `pydantic==2.14.2`, `python-dotenv==1.2.4`, `python-multipart==0.0.33`, `httpx==0.28.1`, `pytest==9.2.0`, `sqlalchemy==2.1.10`, `alembic==1.20.1`, `psycopg[binary]==3.3.10`, `pgvector==0.5.1`, `PyJWT==2.15.1`, `google-genai>=2.34.0`, `pypdf==7.4.2`, `python-docx==1.2.0`, `openpyxl==3.1.5`.
- **Database thực tế**: Neon Cloud **PostgreSQL 16 + `pgvector` + `pg_trgm`** (đã migrate `0001` → `0006`, `/health/ready` → `200`, `pgvector: True`).
- **Giới hạn môi trường máy trạm**: Chưa cài Docker Desktop và PostgreSQL client (`pg_dump` = `NOT_INSTALLED`), nên Docker build và `pg_dump`/`pg_restore` CLI chưa chạy trực tiếp tại máy Windows này.

---

## 2. Trạng thái Kiểm toán theo Module

| Module | Trạng thái | Hiện trạng thực tế đã xác minh | Ghi chú / Giới hạn |
|---|---|---|---|
| **API & Portal** | `DONE` | `main.py` (`X-Request-ID`, `X-Correlation-ID`, CSP, Global 10MB cap, Rate limit, CORS `GET/POST/DELETE/OPTIONS`, `/health/ready` trả `503` khi thiếu DB ở `staging`/`production`), `auth_routes.py`, `admin_routes.py`, `routes.py`, `rag/routes.py` | Tách biệt rõ `demo_ready` vs `ready` |
| **Ingestion** | `DONE` | Streaming 64KB (`413`), magic-byte & zip-bomb/zip-slip guard (`security_scan.py`), 7 parser (`.txt`, `.md`, `.html`, `.csv`, `.pdf`, `.docx`, `.xlsx`), Unicode NFC (`cleaner.py`), `fixed` / `recursive` / `structure_aware` (`chunker.py`), xác thực JWT + RBAC trên `/file`, `/upload`, `/text` | PDF dạng ảnh scan chưa có OCR |
| **Database** | `DONE` | 23 bảng chuẩn hóa (`models.py`), 6 Alembic migrations (`0001`→`0006`), HNSW + GIN `pg_trgm` + GIN `tsvector`, `FORCE ROW LEVEL SECURITY` trên 22 bảng + `rag_app_user` (`NOBYPASSRLS`), `reset_tenant_context()` trên pool | `user_roles`/`role_permissions` đã có schema, runtime đọc `User.role` |
| **Embedding** | `DONE` | `EmbeddingService` (batching, LRU cache, RPM rate-limiter, API + infra cost theo `workload_type`, `reembed_tenant_chunks()`), `GeminiClient` (768d) & `OllamaClient` (retry + timeout) | Chi phí ước tính theo bảng giá cấu hình |
| **Retrieval** | `DONE` | Hybrid RRF (`pgvector` Cosine + PostgreSQL FTS `tsvector` + `pg_trgm` + tiếng Việt không dấu `strip_vietnamese_accents`), metadata filtering, `LexicalPhraseReranker`, pre-filter RBAC & tenant | Đã benchmark song ngữ thực tế |
| **RAG & Citation** | `DONE` | Evidence-first Answering (`evidence_first.py`), `<untrusted_document_evidence>`, Direct/Indirect PI guard, exact quote span verification, numeric + semantic contradiction detection, PII/secret output redaction, token budget trimming | Đã chạy Live E2E trên Neon + Gemini (`verified`, `1.0`) |
| **Security** | `DONE` | `scrypt`, Access/Refresh JWT rotation, `TokenRevocationStore`, `SessionRegistry`, `PasswordResetStore`, `LoginProtectionGuard`, `mask_pii()`, `validate_external_url()` (SSRF), CI blocking (`pip-audit` + Trivy `exit-code: "1"`) | Store session/revocation/rate-limit hiện lưu RAM tiến trình |
| **Evaluation & QA** | `DONE` | 29 chỉ số (`engine.py`), 8 nhóm dataset (`enterprise_eval_dataset.json`), Dashboard history & degradation detection (`dashboard.py`), **181/181 Pytest PASS**, Load test (`run_load_test.py`) | Xem chi tiết tại `docs/Known_Limitations.md` |
