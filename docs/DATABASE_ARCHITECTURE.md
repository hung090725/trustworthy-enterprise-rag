# Database Architecture (Phase 2)

**Nền tảng lưu trữ cố định:** PostgreSQL 16 + `pgvector` (768 dimensions, Cosine distance `<=>`), SQLAlchemy 2.x, Alembic.

## 1. Kiến trúc Kết nối & Transaction
- **Connection Pooling:** `app/db/session.py` khởi tạo SQLAlchemy `Engine` với `pool_pre_ping=True`, `pool_recycle=1800` (tương thích tốt với Neon Postgres serverless/idle timeout).
- **Transaction Boundary & Tenant Isolation:**
  1. `get_db()` mở `Session` và trong khối `finally` luôn gọi `reset_tenant_context(session)` (`RESET ROLE` + `set_config('app.current_tenant_id', '', true)`) trước khi đóng/trả connection về pool, ngăn rò rỉ context giữa các request.
  2. `set_tenant_context(session, tenant_id)` thiết lập `SET LOCAL ROLE rag_app_user` (`NOBYPASSRLS`) và `SELECT set_config('app.current_tenant_id', :tid, true)` theo phạm vi transaction hiện tại.
- **Hybrid Search Pushdown:** `app/db/repository.py` (`hybrid_search_pgvector()`) thực thi truy vấn kết hợp `pgvector` cosine distance (`1 - (e.embedding <=> CAST(:query_embedding AS vector))`) và PostgreSQL Full-Text Search (`ts_rank_cd(dc.content_tsv, ...)`), lọc `tenant_id`, `deleted_at IS NULL`, `classification`, `department` trực tiếp tại SQL layer (`O(1)` bộ nhớ Python).

## 2. Cấu trúc Index & Vector
- **HNSW Index (`0003`):** `ix_embeddings_vector_hnsw` dùng `vector_cosine_ops` (`m = 16`, `ef_construction = 64`) trên `embeddings.embedding`.
- **Trigram GIN (`0003`):** `ix_document_chunks_content_trgm` (`pg_trgm`) hỗ trợ tìm kiếm chuỗi con / từ khóa tiếng Việt.
- **Full-Text GIN (`0004`):** `ix_document_chunks_content_tsv` trên cột `content_tsv` (`tsvector`) tự động cập nhật qua trigger.
- **Embedding Consistency (`app/db/vector_utils.py`):** Kiểm tra `None`, độ dài vector (`expected_dimension=768`), giá trị hữu hạn (`math.isfinite`), lưu `model_name`, `model_version`, `dimension`, `metric_type`, `is_active` trong bảng `embeddings` để hỗ trợ re-embedding không xung đột không gian vector.

## 3. Lịch sử Migration (Alembic)
1. `0001_initial_pgvector_schema`: Kích hoạt `vector`, tạo `tenants`, `users`, `documents`, `document_chunks`, `document_access_grants`, `audit_logs`.
2. `0002_add_chunk_metadata_columns`: Bổ sung `section`, `page_number`, `chunk_strategy` vào `document_chunks`.
3. `0003_vector_indexes_and_rls`: Mở rộng lên 23 bảng doanh nghiệp, HNSW, Trigram GIN, RLS cho 16 bảng mới.
4. `0004_fts_tsvector_gin`: Thêm `content_tsv` + GIN index + trigger đồng bộ.
5. `0005_complete_rls_and_force`: Bật `ENABLE` + `FORCE ROW LEVEL SECURITY` cho đủ 22 bảng có `tenant_id` / `tenants`.
6. `0006_rag_app_user_nobypassrls`: Tạo role `rag_app_user` (`NOBYPASSRLS`) và cấp quyền DML tối thiểu trên schema `public`.
