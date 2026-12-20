# Báo cáo Kiểm toán Toàn bộ Codebase (Giai đoạn 1 – Full Codebase Audit)

> **Dự án:** Trustworthy Enterprise AI Knowledge Intelligence Platform  
> **Trạng thái kiểm toán:** Hoàn tất Giai đoạn 1 (chưa chỉnh sửa mã nguồn ứng dụng, chưa cài thêm dependency mới, không đọc file `.env`)  
> **Baseline kiểm thử:** `python -m pytest -v` → **`34 passed in 0.79s`** (0 failed, 0 skipped)

---

## 1. Hiện trạng môi trường & Dependency thực tế

| Hạng mục | Kết quả kiểm tra thực tế | Ghi chú / Rủi ro |
|---|---|---|
| **Python Runtime** | `Python 3.11.9` | Đáp ứng tốt dự án |
| **Dependencies trong `requirements.txt`** | `fastapi==0.163.2`, `uvicorn==0.54.0`, `pydantic==2.14.2`, `python-dotenv==1.2.4`, `python-multipart==0.0.33`, `httpx==0.28.1`, `pytest==9.2.0` | Mới đủ cho module Ingestion `.txt` và API cơ bản |
| **Packages đã có sẵn toàn cục (chưa khai báo trong `requirements.txt`)** | `google-genai 2.34.0`, `PyJWT 2.15.1`, `cryptography 50.0.2`, `numpy 2.4.6`, `scipy 1.17.1`, `scikit-learn 1.9.1`, `onnxruntime 1.32.0` | Chưa có trong `requirements.txt`, không nên dựa vào khi chưa chốt dependency |
| **PostgreSQL / `pgvector` packages** | **Chưa cài** (`sqlalchemy`, `alembic`, `psycopg`/`asyncpg`, `pgvector` đều thiếu) | Cần người dùng duyệt trước khi cài |
| **PostgreSQL Server & Docker** | **Không tìm thấy** `docker`, `psql`, `pg_ctl` trên `PATH`; không thấy `C:\Program Files\PostgreSQL` hay Docker Desktop | **BLOCKED** cho kiểm thử integration trực tiếp với PostgreSQL + pgvector cục bộ |

---

## 2. Bản đồ Repository & Kiểm tra Mã nguồn hiện có

### 2.1. Mã nguồn ứng dụng (`app/` & `main.py`)
- `main.py` (61 dòng): `create_app()`, `handle_ingestion_error` (L24–27), `handle_validation_error` (L29–40), `GET /health` (L42–50), `include_router(ingestion_router)` (L52).
- `app/core/config.py` (72 dòng): `_parse_int_env()` (L12–20), `_parse_extensions_env()` (L23–36), `Settings` frozen dataclass (L39–50), `get_settings()` (L53–69).
- `app/core/exceptions.py` (58 dòng): `DocumentIngestionError` + 6 lớp con (`DocumentNotFoundError` 404, `EmptyDocumentError` 400, `UnsupportedFormatError` 415, `DocumentReadError` 400, `InvalidChunkConfigError` 422, `AccessDeniedPathError` 403).
- `app/api/schemas.py` (72 dòng): `ChunkMetadataSchema`, `IngestFileRequest`, `IngestTextRequest`, `IngestResponse`, `DocumentListResponse`, `HealthResponse`, `ErrorResponse`.
- `app/api/routes.py` (179 dòng): `_to_ingest_response()` (L28–47), `_resolve_safe_document_path()` (L50–60), `GET /documents` (L63–79), `POST /file` (L82–103), `POST /upload` (L106–157), `POST /text` (L160–179).
- `app/ingestion/loader.py` (129 dòng): `LoadedDocument`, `BaseDocumentLoader`, `TextDocumentLoader`, `DocumentLoaderFactory`, `load_document()`.
- `app/ingestion/cleaner.py` (32 dòng): `clean_text()` (NFC, CRLF/CR → LF, gộp khoảng trắng ngang, tối đa 1 dòng trống).
- `app/ingestion/chunker.py` (136 dòng): `TextChunk`, `validate_chunk_config()`, `_find_word_boundary_end()`, `_find_word_boundary_next_start()`, `chunk_text()`.
- `app/ingestion/pipeline.py` (85 dòng): `IngestionResult`, `IngestionPipeline.process_file()`, `process_raw_text()`.

### 2.2. Kiểm thử (`tests/`) & Dữ liệu mẫu (`data/mock_documents/`)
- `tests/test_api.py` (146 dòng, 9 tests), `tests/test_chunker.py` (101 dòng, 12 tests với parametrize), `tests/test_cleaner.py` (35 dòng, 4 tests), `tests/test_loader.py` (100 dòng, 9 tests). Tổng: **34 tests PASSED**.
- `data/mock_documents/`: 5 file `.txt` dữ liệu giả lập ABC Corporation.

---

## 3. Bảng Kiểm toán Tổng thể theo Module

| Module | Trạng thái | Hiện trạng | Vấn đề (kèm `[file:dòng]`) | Mức độ ưu tiên | Hành động đề xuất |
|---|---|---|---|---|---|
| **API** | `PARTIAL` | 5 endpoints (`/health`, `/documents`, `/file`, `/upload`, `/text`) + schema Pydantic v2 + handler lỗi chuẩn hóa | 1. `/upload` gọi `await file.read()` trước khi kiểm tra `max_file_size_bytes` (`routes.py:136, 140`) → rủi ro DoS/OOM.<br>2. `/text` không giới hạn kích thước `content` (`schemas.py:31`, `routes.py:169–179`).<br>3. `source_file` chấp nhận chuỗi toàn khoảng trắng hoặc tên `".."` / `"."` (`schemas.py:30`, `routes.py:171`).<br>4. Thiếu catch-all handler cho lỗi ngoài ý muốn, thiếu CORS, rate limit, request ID & structured logging (`main.py:13–53`). | **High** | Đọc streaming theo chunk 64KB + trả `413` cho quá dung lượng; giới hạn `content` trên `/text`; validate `source_file` chặt hơn; thêm middleware request ID & logging chuẩn. |
| **Ingestion** | `PARTIAL` | Hỗ trợ `.txt` UTF-8-SIG, chuẩn hóa NFC tiếng Việt, chia đoạn giữ ranh giới từ và bất biến slice `start_position:end_position` | 1. Chưa có parser `.pdf`, `.docx`, `.md` (chỉ có interface `BaseDocumentLoader` ở `loader.py:26–33`).<br>2. `config.py:65–68` không fail-fast nếu `DEFAULT_CHUNK_SIZE <= 0`, `overlap >= size` hay `MAX_FILE_SIZE_BYTES <= 0`.<br>3. `routes.py:131` đọc `settings.allowed_extensions`, còn `TextDocumentLoader` hardcode `(".txt",)` (`loader.py:39`).<br>4. Chưa lưu hash nội dung (`sha256`), versioning hay deduplication tài liệu. | **Medium** | Bổ sung validation cấu hình tại `get_settings()`; thêm `content_hash` & idempotency khi lưu DB; mở rộng `PdfDocumentLoader` / `DocxDocumentLoader` ở Lượt 3. |
| **Database** | `NOT STARTED` / `BLOCKED` | Chưa có database, schema, ORM, migration hay index | Toàn bộ tầng lưu trữ bắt buộc (**PostgreSQL + pgvector**) chưa tồn tại. Máy local hiện chưa cài PostgreSQL và Docker Desktop (**BLOCKED** cho test DB trực tiếp). | **Critical** | Cài/chốt môi trường PostgreSQL + pgvector (Docker hoặc PostgreSQL hosted/Neon); thiết kế schema chuẩn (`tenants`, `users`, `roles`, `documents`, `document_versions`, `document_chunks` có cột `vector`, `audit_logs`, `eval_runs`) + Alembic migrations + RLS/tenant isolation + index HNSW/GIN. |
| **Embedding** | `NOT STARTED` | Chưa triển khai | Chưa có interface `EmbeddingProvider`, batching, retry/backoff, kiểm tra chiều vector (`dim`) hay lưu metadata model version. | **High** | Thiết kế `BaseEmbeddingProvider` trong `app/embeddings/` hỗ trợ cắm provider cấu hình qua `.env` (chỉ chốt khi người dùng duyệt provider). |
| **Retrieval** | `NOT STARTED` | Chưa triển khai | Chưa có vector similarity search (pgvector), lexical/BM25 FTS, hybrid search (RRF), metadata + **permission filtering (RBAC/tenant)** hay reranking. | **Critical** | Sau khi có DB: xây retrieval lọc quyền **trước** khi xếp hạng (pre-filter theo `tenant_id` & `allowed_roles`) + hybrid search + reranker interface. |
| **LLM & Verification** | `NOT STARTED` | Chưa triển khai | Chưa có grounded generation, prompt guardrails chống prompt injection, cơ chế **Evidence-first Answering** (trích bằng chứng → tách claim → sinh câu trả lời → verify từng claim khớp `[start_position:end_position]`) hay phát hiện thiếu bằng chứng. | **Critical** | Triển khai tầng `app/rag/` theo kiến trúc `Evidence-first Answering`, bắt buộc từ chối trả lời khi bằng chứng không đạt ngưỡng tin cậy. |
| **Security** | `PARTIAL` | Đã chặn Path Traversal ở `/file` (`routes.py:50–60`), `.env` nằm trong `.gitignore`, dữ liệu mock sạch | 1. **Chưa có Authentication / Authorization / RBAC / Tenant Isolation** (bất kỳ ai gọi API đều truy cập được toàn bộ `/documents` & `/file`).<br>2. `loader.py:119–129` chưa tự kiểm tra `allowed_dir` (thiếu phòng thủ nhiều lớp).<br>3. `_resolve_safe_document_path()` chưa chặn null byte `\x00` và chưa chặn symlink trỏ ra ngoài explicit hơn (`routes.py:50–60`).<br>4. Thông báo lỗi trả thẳng `{exc}` từ `UnicodeDecodeError`/`OSError` (`routes.py:148`, `loader.py:63, 78, 81`).<br>5. Không có audit log truy cập tài liệu và không có security headers. | **Critical** | Ngắn hạn (không cần dependency): vá streaming upload, null byte, `allowed_dir` tại `loader.py`, sanitize error detail. Trung hạn (Lượt 2): JWT auth, RBAC, tenant isolation, PostgreSQL RLS, audit logs, security headers, rate limiting. |
| **Evaluation & QA** | `PARTIAL` | `34/34` unit/API tests Ingestion pass (`0.79s`) | 1. Thiếu test biên trên API cho `/upload` quá dung lượng, 0 byte, whitespace, UTF-8 hỏng; thiếu test `/text` giới hạn kích thước & `source_file` xấu.<br>2. Hoàn toàn chưa có golden dataset, benchmark retrieval (`Recall@K`, `MRR`, `nDCG`), benchmark generation (`Faithfulness`, `Citation Precision/Recall`, `Abstention accuracy`) hay security regression suite. | **High** | Bổ sung ngay test biên còn thiếu cho Ingestion; xây bộ eval định lượng & dataset kiểm chứng ở Lượt 4 (chỉ chạy đo thật, không bịa số liệu). |
| **Production / DevSecOps** | `NOT STARTED` | Chưa có Dockerfile, compose, CI/CD, backup/restore hay monitoring | Chưa có `Dockerfile`, `docker-compose.yml` (PostgreSQL+pgvector), GitHub Actions CI, `/ready` readiness probe kiểm tra DB, backup/restore runbook. | **Medium** | Thực hiện ở Lượt 5 sau khi các tầng Security, DB, RAG và Eval ổn định. |

---

## 4. Phân biệt Tính năng Thực tế vs Mô tả Tài liệu

- **Thực sự đã có (`DONE`):** Đọc `.txt` UTF-8-SIG, làm sạch Unicode NFC tiếng Việt, chunking có overlap theo ranh giới từ + metadata vị trí chính xác, 5 API endpoints FastAPI, bảo vệ Path Traversal ở `/file`, dữ liệu giả lập ABC Corporation, `34/34` Pytest pass.
- **Đang làm dở / cần vá (`PARTIAL`):** Bảo mật & validation tầng API/Loader (đọc streaming `/upload`, giới hạn `/text`, sanitize lỗi, kiểm tra `allowed_dir` trong `loader.py`, validate cấu hình khởi động).
- **Mới mô tả trong lộ trình / tài liệu (`NOT STARTED`):** PostgreSQL + pgvector, migrations, Auth/RBAC/Tenant isolation, PDF/DOCX loader, Embedding, Hybrid Retrieval, Reranking, Grounded RAG, Evidence-first Answering, Citation Verification, AI Evaluation benchmark, Docker/CI-CD.
- **Chênh lệch tài liệu cần cập nhật sau:** `docs/week1_scope.md:29` từng nêu `"FAISS, Qdrant, pgvector, v.v."` như ví dụ chung — theo quyết định mới, **PostgreSQL + pgvector** là nền tảng lưu trữ bắt buộc duy nhất.

---

## 5. Lộ trình triển khai ưu tiên (5 Lượt an toàn)

| Lượt | Mục tiêu | Hạng mục chính | Tiêu chí xong (`DONE`) |
|---|---|---|---|
| **Lượt 1 (Hiện tại)** | Audit & Baseline | Quét toàn bộ repo, đọc code thật, chạy `34/34` tests, lập bảng rủi ro & roadmap | **DONE** (báo cáo này) |
| **Lượt 1.5 (Quick Hardening — không đổi schema, không cài package mới)** | Vá lỗi bảo mật/độ tin cậy hiện có của Ingestion | Streaming upload 64KB + kiểm tra size sớm; giới hạn payload `/text`; chặn null byte/`..`/`.`/whitespace `source_file`; phòng thủ `allowed_dir` trong `loader.py`; fail-fast `config.py`; sanitize lỗi trả về; bổ sung test biên còn thiếu | Toàn bộ tests cũ + mới `PASS`, giữ tương thích ngược API |
| **Lượt 2** | Security & Database (`PostgreSQL + pgvector`) | Dependencies được duyệt, `docker-compose.yml` pgvector, SQLAlchemy + Alembic migrations, schema đa tenant + vector, RLS, JWT Auth + RBAC + Audit Logs, `/ready` | Migration upgrade/downgrade chạy thật, test cách ly quyền truy cập `PASS` |
| **Lượt 3** | Core AI Engineering & Evidence-first Answering | `PdfDocumentLoader`/`DocxDocumentLoader`, `EmbeddingProvider`, Hybrid Retrieval (pgvector + FTS + pre-filter RBAC), Reranker, Grounded Generation + `Evidence-first Answering` + Citation Verification | Retrieval & citation verify khớp `start_position:end_position` thật trên tập test |
| **Lượt 4** | Evaluation & QA | Golden dataset giả lập, metrics (`Recall@K`, `MRR`, `nDCG`, `Citation Precision`, `Abstention`), security tests (prompt injection, cross-tenant leak, IDOR) | Báo cáo đo kiểm thật, không số liệu giả |
| **Lượt 5** | Production | Dockerfile, CI/CD, monitoring/structured logs, backup/restore pgvector, tài liệu vận hành | Smoke test triển khai container thành công |
