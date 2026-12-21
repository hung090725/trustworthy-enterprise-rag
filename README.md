# Trustworthy Enterprise RAG Platform

> **Nền tảng AI tri thức doanh nghiệp có kiểm chứng, bảo mật và đánh giá chất lượng**  
> Kiến trúc: **Modular Monolith (Python 3.11+ / FastAPI / SQLAlchemy / PostgreSQL 16 + pgvector 768d / Gemini & Ollama)**  
> Trạng thái kiểm chứng hiện tại: **181/181 Pytest PASS** (`python -m pytest -q`) · **Alembic `0006_rag_app_user_nobypassrls` (head)** trên Neon PostgreSQL (22 bảng `FORCE ROW LEVEL SECURITY`)

---

## 1. Tổng quan hệ thống đang chạy

**Trustworthy Enterprise RAG Platform** là nền tảng quản trị và hỏi đáp tri thức doanh nghiệp theo kiến trúc **Evidence-first Answering**:

- **Multi-Tenant & RBAC/ABAC Fail-Closed**: Cô lập dữ liệu theo `tenant_id` (PostgreSQL RLS + kiểm tra quyền ở Backend trước khi truy xuất và trước khi đưa ngữ cảnh vào LLM). Hỗ trợ `super_admin`, `org_admin`, `department_manager`, `employee`, `viewer`, `auditor`.
- **Hardened Ingestion 12 bước**: Streaming upload 64KB (`413` sớm), kiểm tra magic bytes, chặn file thực thi, chống zip-bomb/zip-slip, hỗ trợ `.txt`, `.md`, `.html`, `.csv`, `.pdf`, `.docx`, `.xlsx` (`openpyxl`), chuẩn hóa Unicode NFC tiếng Việt, và chunking `fixed` / `recursive` / `structure_aware`.
- **Swappable AI & Embedding Engineering**: Hỗ trợ chuyển đổi giữa **Gemini Free API** (`gemini-embedding-001` 768d, `gemini-3.5-flash-lite`) và **Ollama Local** (`nomic-embed-text`, `qwen2.5:7b`), kèm batching, LRU cache, rate limiter, cost guard, retry, circuit breaker, và re-embedding có phiên bản.
- **Hybrid Retrieval + Reranking**: Kết hợp Vector Cosine (`pgvector` HNSW) + PostgreSQL Full-Text Search (`tsvector` + `GIN`) + `pg_trgm` + tiếng Việt không dấu qua **RRF**, tinh chỉnh bằng `LexicalPhraseReranker`.
- **Evidence-first & Anti-Hallucination**: Bọc dữ liệu tài liệu như `<untrusted_document_evidence>`, chống Prompt Injection, kiểm chứng trích dẫn nguyên văn (`start_position`–`end_position`), phát hiện mâu thuẫn đa nguồn, và từ chối (`insufficient_evidence`) khi thiếu bằng chứng.
- **Evaluation & Observability**: 29 chỉ số đánh giá (Retrieval, Answer, Performance, Security), Evaluation Dashboard theo dõi suy giảm, PII-safe JSON logging, `X-Request-ID`/`X-Correlation-ID`, `/metrics`, và Web Portal 15 màn hình tại `/`.

---

## 2. Khởi chạy nhanh (Quickstart)

### Chạy 1 chạm trên Windows
Bấm đúp [`start_platform.bat`](start_platform.bat) hoặc chạy:
```powershell
Copy-Item .env.example .env
pip install -r requirements.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```
- **Web Portal (15 màn hình):** `http://127.0.0.1:8000/`
- **Swagger API Docs:** `http://127.0.0.1:8000/docs`
- **Kiểm tra toàn bộ Test & Production Hygiene:**
```powershell
python -m pytest -q
python scripts/verify_production_readiness.py
```

### Chạy với Docker Compose (PostgreSQL + pgvector + Migrate + API)
```powershell
docker compose --profile app up --build
```

---

## 3. Bộ tài liệu bàn giao kỹ thuật (Engineering Handover)

| Tài liệu | Nội dung chính |
|---|---|
| [`docs/Architecture.md`](docs/Architecture.md) | Kiến trúc Modular Monolith & sơ đồ Mermaid System Architecture |
| [`docs/Data_Flow.md`](docs/Data_Flow.md) | Luồng Ingestion 12 bước & Hybrid Retrieval (Mermaid) |
| [`docs/Database_Schema.md`](docs/Database_Schema.md) | Thiết kế 23 bảng PostgreSQL + pgvector & sơ đồ Database ERD (Mermaid) |
| [`docs/API_Documentation.md`](docs/API_Documentation.md) | Đặc tả toàn bộ REST API endpoints |
| [`docs/Security_Architecture.md`](docs/Security_Architecture.md) | Auth, RBAC, Multi-tenancy & sơ đồ Security Boundaries (Mermaid) |
| [`docs/Threat_Model.md`](docs/Threat_Model.md) | Phân tích mối đe dọa STRIDE & OWASP Top 10 / LLM Top 10 |
| [`docs/RAG_Evaluation_Methodology.md`](docs/RAG_Evaluation_Methodology.md) | 29 chỉ số đánh giá, 8 nhóm dataset & sơ đồ Evaluation Pipeline (Mermaid) |
| [`docs/Testing_Guide.md`](docs/Testing_Guide.md) | Hướng dẫn chạy Unit, Integration, E2E, Edge, Property & Load Test |
| [`docs/Deployment_Guide.md`](docs/Deployment_Guide.md) | Triển khai 4 môi trường, Docker, CI/CD & Scanning |
| [`docs/Backup_and_Recovery_Guide.md`](docs/Backup_and_Recovery_Guide.md) | Quy trình Backup, Restore & Disaster Recovery |
| [`docs/Environment_Variables.md`](docs/Environment_Variables.md) | Danh mục đầy đủ biến môi trường `.env` |
| [`docs/Troubleshooting.md`](docs/Troubleshooting.md) | Hướng dẫn xử lý sự cố thường gặp |
| [`docs/Known_Limitations.md`](docs/Known_Limitations.md) | Giới hạn hiện tại của hệ thống (trung thực 100%) |
| [`docs/ADR.md`](docs/ADR.md) | Các quyết định kiến trúc (Architecture Decision Records) |

> **Hồ sơ học tập Tuần 1 & Tuần 2**: Lưu nguyên trạng tại [`reports/week_01/`](reports/week_01/), [`reports/week_02/`](reports/week_02/) và nhánh `week-02-submission`.
