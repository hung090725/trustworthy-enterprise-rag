# Trustworthy Enterprise RAG Platform

> **Nền tảng AI tri thức doanh nghiệp có kiểm chứng, bảo mật và đánh giá chất lượng**  
> Kiến trúc: **Modular Monolith (Python 3.11+ / FastAPI / SQLAlchemy / PostgreSQL 16 + pgvector 768d / Gemini & Ollama)**

---

## 1. Trạng thái hệ thống đã xác minh thực tế

- **Kiểm thử tự động**: `python -m pytest -q` → **`181 passed`** (Unit, Integration, Security, E2E, Edge, Property, Load).
- **Database & RLS thực tế (Neon PostgreSQL 16 + pgvector)**:
  - Đã áp dụng 6 migrations (`0001` → `0006_rag_app_user_nobypassrls`).
  - `/health/ready` trả `200` (`reachable: True`, `pgvector: True`); ở `staging`/`production` trả `503 not_ready` nếu thiếu DB.
  - `python scripts/verify_rls_isolation.py` xác nhận **22 bảng bật `FORCE ROW LEVEL SECURITY`**, role `rag_app_user` (`NOBYPASSRLS`) cô lập tuyệt đối dữ liệu giữa các tenant (`OTHER_TENANT(docs=0, chunks=0)`).
- **Live E2E (`Neon + pgvector + Gemini API`)**: `POST /api/v1/rag/ask` (`use_db=true`) trả `200`, `status="verified"`, `verification_ratio=1.0`.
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
- **Web Portal (15 màn hình + Session Chat History):** `http://127.0.0.1:8000/`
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
| [`docs/Architecture.md`](docs/Architecture.md) & [`docs/Data_Flow.md`](docs/Data_Flow.md) | Kiến trúc hệ thống & luồng Ingestion/Retrieval (Mermaid) |
| [`docs/Database_Schema.md`](docs/Database_Schema.md) | Thiết kế 23 bảng PostgreSQL + pgvector & Database ERD (Mermaid) |
| [`docs/API_Documentation.md`](docs/API_Documentation.md) | Đặc tả toàn bộ REST API endpoints |
| [`docs/Security_Architecture.md`](docs/Security_Architecture.md), [`docs/security_audit_phase8.md`](docs/security_audit_phase8.md) & [`docs/Threat_Model.md`](docs/Threat_Model.md) | Kiến trúc bảo mật, các bản vá P0/P1/P2 & Threat Model |
| [`docs/RAG_Evaluation_Methodology.md`](docs/RAG_Evaluation_Methodology.md) & [`docs/AI_Evaluation_Report.md`](docs/AI_Evaluation_Report.md) | 29 chỉ số đánh giá, đối chiếu implementation & phân tích failure cases |
| [`docs/Testing_Guide.md`](docs/Testing_Guide.md) & [`docs/Test_Reports.md`](docs/Test_Reports.md) | Hướng dẫn chạy kiểm thử & báo cáo kết quả thực tế |
| [`docs/Deployment_Guide.md`](docs/Deployment_Guide.md) & [`docs/Backup_and_Recovery_Guide.md`](docs/Backup_and_Recovery_Guide.md) | Hướng dẫn triển khai 4 môi trường, CI/CD & Backup/Restore |
| [`docs/Environment_Variables.md`](docs/Environment_Variables.md), [`docs/Troubleshooting.md`](docs/Troubleshooting.md), [`docs/Known_Limitations.md`](docs/Known_Limitations.md) & [`docs/ADR.md`](docs/ADR.md) | Biến môi trường, xử lý sự cố, giới hạn công khai & ADR |

### Hồ sơ thực tập lịch sử (Giữ nguyên trạng, không chỉnh sửa)
- **Tuần 1**: [`reports/week_01/`](reports/week_01/) · [`docs/week1_ai_verification.md`](docs/week1_ai_verification.md) · [`docs/week1_scope.md`](docs/week1_scope.md)
- **Tuần 2**: [`reports/week_02/`](reports/week_02/) · [`docs/week2/`](docs/week2/) · nhánh `week-02-submission`
