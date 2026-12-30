# Trustworthy Enterprise RAG Platform

> **Nền tảng AI tri thức doanh nghiệp có kiểm chứng, bảo mật và đánh giá chất lượng**  
> Kiến trúc: **Modular Monolith (Python 3.11+ / FastAPI / SQLAlchemy / PostgreSQL 16 + pgvector 768d / Gemini & Ollama)**

---

## 1. Trạng thái hệ thống đã xác minh thực tế

- **Kiểm thử tự động**: `python -m pytest -q` → **`336 passed, 1 warning in 43.37s`** (Unit, Integration, Security, Ingestion State Machine, Advanced RAG, MCP Top 10, DevSecOps/Observability Contract, E2E, Edge, Property, Load).
- **Database & RLS thực tế (PostgreSQL 16 + pgvector)**:
  - Kho mã hiện có **15 Alembic migrations** (`0001_initial_pgvector_schema.py` → `0015_kg_rls_and_pgroonga_fts.py`), bao gồm `0006_rag_app_user_nobypassrls`, `halfvec`, `HNSW iterative_scan`, và `KG RLS + PGroonga FTS`.
  - `/health/ready` trả `200` (`reachable: True`, `pgvector: True`); ở `staging`/`production` trả `503 not_ready` nếu thiếu DB.
  - `python scripts/verify_rls_isolation.py` xác nhận **22 bảng bật `FORCE ROW LEVEL SECURITY`**, role `rag_app_user` (`NOBYPASSRLS`) cô lập tuyệt đối dữ liệu giữa các tenant (`OTHER_TENANT(docs=0, chunks=0, users=0, audits=0, convs=0, jobs=0)`).
- **Live E2E (`Neon + pgvector + Gemini API`)**: `POST /api/v1/rag/ask` (`use_db=true`, `top_k=3`) trả `200`, `status="verified"`, `verification_ratio=1.0` (`CLAIMS: 4`, `REJECTED: 0`).
- **Giới hạn đã công khai**: Xem đầy đủ 8 giới hạn thực tế tại [`docs/Known_Limitations.md`](docs/Known_Limitations.md) (bao gồm việc Docker build & `pg_dump` chưa chạy trên máy trạm Windows không cài Docker/PG client).

---

## 2. Khởi chạy nhanh (Quickstart)

### Chạy 1 chạm trên Windows
Bấm đúp [`start_platform.bat`](start_platform.bat) hoặc chạy:
```powershell
Copy-Item .env.example .env
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```
- **Web Portal React/shadcn (10 tab chính + các màn hình chuyên sâu & Session Chat History):** `http://127.0.0.1:8000/` *(giao diện HTML rút gọn 8 tab tại `http://127.0.0.1:8000/legacy`)*
- **Swagger API Docs:** `http://127.0.0.1:8000/docs`
- **Chạy kiểm thử & hygiene:**
```powershell
python -m pytest -q
python scripts/verify_production_readiness.py
```

---

## 3. Tài liệu kỹ thuật hệ thống & Hồ sơ thực tập

### Tài liệu hệ thống hiện hành (`docs/`)
| Tài liệu | Nội dung chính |
|---|---|
| [`docs/full_codebase_audit.md`](docs/full_codebase_audit.md) | Kiểm toán codebase đồng bộ theo mã nguồn hiện tại |
| [`docs/module_map.md`](docs/module_map.md) | Bản đồ toàn bộ module `app/`, `alembic/`, `scripts/`, `tests/` |
| [`docs/architecture.md`](docs/architecture.md) & [`docs/data_flow.md`](docs/data_flow.md) | Kiến trúc hệ thống & luồng Ingestion/Retrieval (Mermaid) |
| [`docs/Database_Schema.md`](docs/Database_Schema.md) | Thiết kế 23 bảng lõi ban đầu (hiện mở rộng lên 25 bảng ORM trong `app/db/models.py` + 4 bảng HITL/ISO 42001 qua 15 migrations) & Database ERD (Mermaid) |
| [`docs/API_Documentation.md`](docs/API_Documentation.md) | Đặc tả toàn bộ REST API endpoints |
| [`docs/Security_Architecture.md`](docs/Security_Architecture.md), [`docs/SECURITY_AUDIT.md`](docs/SECURITY_AUDIT.md), [`docs/SECURITY_REMEDIATION_REPORT.md`](docs/SECURITY_REMEDIATION_REPORT.md), [`docs/SECURITY_TEST_PLAN.md`](docs/SECURITY_TEST_PLAN.md) & [`docs/Threat_Model.md`](docs/Threat_Model.md) | Kiến trúc bảo mật, kiểm toán Phase 1, khắc phục P0/P1 & Threat Model |
| [`docs/DATABASE_ARCHITECTURE.md`](docs/DATABASE_ARCHITECTURE.md), [`docs/DATA_LIFECYCLE.md`](docs/DATA_LIFECYCLE.md) & [`docs/DATABASE_RECOVERY_GUIDE.md`](docs/DATABASE_RECOVERY_GUIDE.md) | Pooling, Transaction/RLS, vòng đời dữ liệu & hướng dẫn khôi phục |
| [`docs/INGESTION_ARCHITECTURE.md`](docs/INGESTION_ARCHITECTURE.md) | Đánh giá 7 định dạng, chunking & Ingestion State Machine |
| [`docs/RAG_ARCHITECTURE.md`](docs/RAG_ARCHITECTURE.md), [`docs/RETRIEVAL_DESIGN.md`](docs/RETRIEVAL_DESIGN.md), [`docs/EVIDENCE_VERIFICATION.md`](docs/EVIDENCE_VERIFICATION.md) & [`docs/RAG_FAILURE_ANALYSIS.md`](docs/RAG_FAILURE_ANALYSIS.md) | Kiến trúc RAG, Hybrid Retrieval, kiểm chứng Citation & phân tích lỗi |
| [`docs/RAG_Evaluation_Methodology.md`](docs/RAG_Evaluation_Methodology.md) & [`docs/AI_Evaluation_Report.md`](docs/AI_Evaluation_Report.md) | 29 chỉ số đánh giá, đối chiếu implementation & phân tích failure cases |
| [`docs/Testing_Guide.md`](docs/Testing_Guide.md), [`docs/Test_Reports.md`](docs/Test_Reports.md) & [`docs/Final_Acceptance_Audit.md`](docs/Final_Acceptance_Audit.md) | Hướng dẫn kiểm thử, kết quả thực tế & biên bản nghiệm thu cuối |
| [`docs/Deployment_Guide.md`](docs/Deployment_Guide.md) & [`docs/Backup_and_Recovery_Guide.md`](docs/Backup_and_Recovery_Guide.md) | Hướng dẫn triển khai 4 môi trường, CI/CD & Backup/Restore |
| [`docs/Environment_Variables.md`](docs/Environment_Variables.md), [`docs/Troubleshooting.md`](docs/Troubleshooting.md), [`docs/Known_Limitations.md`](docs/Known_Limitations.md) & [`docs/ADR.md`](docs/ADR.md) | Biến môi trường, xử lý sự cố, giới hạn công khai & ADR |

### Hồ sơ thực tập (Tuần 1 – Tuần 4)
*(Lưu ý: Thư mục `reports/` được loại trừ khỏi Git theo `.gitignore` để giữ sạch nhánh sản xuất `main`; từng đợt nộp đầy đủ mã nguồn + Word + bằng chứng được đóng gói riêng trên các nhánh `week-02-submission`, `week-03-submission` và `week-04-submission`.)*
- **Tuần 1**: `reports/week_01/` *(cục bộ)* · [`docs/week1_ai_verification.md`](docs/week1_ai_verification.md) · [`docs/week1_scope.md`](docs/week1_scope.md)
- **Tuần 2**: `reports/week_02/` · [`docs/week2/`](docs/week2/) · nhánh [`week-02-submission`](https://github.com/hung090725/trustworthy-enterprise-rag/tree/week-02-submission)
- **Tuần 3**: `reports/week_03/` · `reports/week_03/Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_3.docx` · nhánh [`week-03-submission`](https://github.com/hung090725/trustworthy-enterprise-rag/tree/week-03-submission)
- **Tuần 4**: `reports/week_04/` · `reports/week_04/Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_4.docx` · nhánh MR Mức 1 [`refactor/ingestion-sort-stdlib-imports`](https://github.com/hung090725/trustworthy-enterprise-rag/tree/refactor/ingestion-sort-stdlib-imports) (`b513a6a`) · nhánh nộp [`week-04-submission`](https://github.com/hung090725/trustworthy-enterprise-rag/tree/week-04-submission)
