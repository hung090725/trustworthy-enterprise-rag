# GIAI ĐOẠN 3 – DATABASE ENGINEERING (POSTGRESQL + PGVECTOR)

> **Hệ quản trị bắt buộc:** PostgreSQL 16 + `pgvector` + `pg_trgm` (không dùng ChromaDB, Pinecone, Qdrant, Weaviate hay FAISS).  
> **Nguyên tắc chuẩn hóa:** Không tạo bảng trùng lặp (`tenants` đảm nhiệm vai trò `organizations`; `document_access_grants` đảm nhiệm vai trò `document_access`).

---

## 1. Đối chiếu 23 Nhóm Bảng & Quan hệ Chuẩn hóa

| Nhóm | Bảng trong Schema (`app/db/models.py`) | Vai trò & Ràng buộc chính |
|---|---|---|
| **Tổ chức & Phòng ban** | `tenants` *(organizations)*, `departments` | `tenants.slug` UNIQUE, `deleted_at` (soft delete); `departments(tenant_id, code)` UNIQUE |
| **Người dùng & RBAC** | `users`, `roles`, `permissions`, `user_roles`, `role_permissions` | `users.hashed_password` (`scrypt`, không lưu plaintext), `users(tenant_id, email)` UNIQUE, `deleted_at` |
| **Tài liệu & Phiên bản** | `documents`, `document_versions`, `document_chunks`, `document_tags`, `document_access_grants`, `ingestion_jobs` | `documents(tenant_id, source_file, file_hash_sha256)` UNIQUE, `CheckConstraint` cho `classification`, `status`, `chunk_size > 0`, `0 <= overlap < chunk_size`, `deleted_at` |
| **Vector Đa Mô hình** | `embeddings` | `(chunk_id, model_name, model_version)` UNIQUE, `dimension > 0`, `metric_type`, `vector_status` (`ready`/`pending`/`invalid_dimension`/`failed`), `embedding VECTOR(768)` + `is_active` |
| **Hội thoại & Kiểm chứng** | `conversations`, `messages`, `citations`, `feedback` | Theo dõi câu hỏi, `verification_ratio`, `quoted_text`, `start_position..end_position`, `feedback.rating IN (-1, 1)` |
| **Đánh giá AI** | `evaluation_datasets`, `evaluation_cases`, `evaluation_runs`, `evaluation_results` | Lưu golden dataset, cấu hình model từng lần chạy và chỉ số `Recall@K`, `MRR`, `QuoteHitRate`, `AbstentionAccuracy` |
| **Kiểm toán** | `audit_logs` | Nhật ký `request_id`, `action`, `outcome IN ('allow', 'deny', 'error')`, `details_json` (JSONB) |

---

## 2. Thiết kế `pgvector` & Chiến lược Re-embedding

- **Kiểu & Metric:** `Vector(settings.embedding_dimension)` (mặc định `768`, đồng nhất giữa `gemini-embedding-001` với `output_dimensionality=768` và `nomic-embed-text` trên Ollama), dùng **Cosine distance (`<=>` / `vector_cosine_ops`)**.
- **Indexing:**
  - `ix_document_chunks_embedding_hnsw` (HNSW cosine index trên `document_chunks.embedding`).
  - `ix_embeddings_vector_hnsw` (HNSW cosine index trên `embeddings.embedding`).
  - `ix_document_chunks_content_trgm` (GIN trigram index hỗ trợ Full-text / Hybrid search).
- **Xử lý vector NULL hoặc sai dimension (`app/db/vector_utils.py`):**
  - `validate_vector_payload()` chặn vector `None`, sai số chiều (`len != expected_dimension`), hoặc chứa `NaN`/`Infinity` trước khi ghi xuống DB.
  - Truy vấn SQL trong `build_pgvector_hybrid_sql()` luôn kèm `dc.embedding IS NOT NULL`.
- **Chiến lược Re-embedding khi đổi model (`check_reembedding_required()`):**
  1. Tạo các dòng `embeddings` mới cho `model_name` / `model_version` mới với `is_active=false` (không làm gián đoạn tìm kiếm hiện tại).
  2. Điền đủ `VECTOR` và kiểm tra độ phủ + benchmark trên `evaluation_runs`.
  3. Chuyển `is_active=true` sang model mới trong **1 transaction**, đồng thời cập nhật `document_chunks.embedding` nếu cùng dimension (hoặc giữ nguyên `embeddings` riêng nếu khác dimension).
- **Cách ly tổ chức (Organization Isolation):** Mọi bảng nghiệp vụ đều có `tenant_id NOT NULL` + Index theo `tenant_id` + **Row-Level Security (RLS)** kiểm tra `app.current_tenant_id` fail-closed.

---

## 3. Chiến lược Migration & Rollback (`alembic/versions/`)

| Revision | Mục tiêu | An toàn dữ liệu Production |
|---|---|---|
| `0001_initial_pgvector_schema` | Bật extension `vector` & `pg_trgm`, tạo 6 bảng lõi, HNSW index và RLS | Tạo nền tảng ban đầu |
| `0002_enterprise_schema_expansion` | Thêm cột `deleted_at`/`department_id`/`version_id` (nullable/default) và 17 bảng mới | **Không `DROP TABLE`, không xóa dữ liệu đang có** |
| `0003_vector_indexes_and_rls` | Tạo HNSW index trên `embeddings`, GIN `pg_trgm` trên `document_chunks.content`, bật RLS cho toàn bộ 16 bảng tenant mới | Chạy online an toàn (`IF NOT EXISTS`), có `downgrade()` đầy đủ |
