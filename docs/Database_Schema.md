# Database Schema — PostgreSQL 16 + pgvector (23 Tables)

## 1. Tổng quan

Cơ sở dữ liệu sử dụng **PostgreSQL 16** với extension `vector` (`pgvector`) và `pg_trgm`, quản lý schema bằng **Alembic** (`0001` → `0004_fts_tsvector_gin`). Toàn bộ bảng nghiệp vụ đều có `tenant_id` và áp dụng **Row Level Security (RLS)** thông qua `app.current_tenant_id`.

## 2. Sơ đồ quan hệ thực thể (Database ERD)

```mermaid
erDiagram
    tenants ||--o{ departments : has
    tenants ||--o{ users : contains
    tenants ||--o{ roles : defines
    tenants ||--o{ documents : owns
    tenants ||--o{ conversations : hosts
    tenants ||--o{ audit_logs : records

    users ||--o{ user_roles : assigned
    roles ||--o{ user_roles : maps
    roles ||--o{ role_permissions : grants
    permissions ||--o{ role_permissions : maps

    documents ||--o{ document_versions : versions
    documents ||--o{ document_chunks : splits_into
    document_versions ||--o{ document_chunks : tracks
    document_chunks ||--o{ embeddings : stores_vectors
    documents ||--o{ document_access_grants : restricts
    documents ||--o{ document_tags : tagged
    documents ||--o{ ingestion_jobs : processed_by

    conversations ||--o{ messages : contains
    messages ||--o{ citations : cites
    messages ||--o{ feedback : receives

    evaluation_datasets ||--o{ evaluation_cases : contains
    evaluation_datasets ||--o{ evaluation_runs : evaluated_by
    evaluation_runs ||--o{ evaluation_results : produces
```

## 3. Các Index & Ràng buộc quan trọng

- **Vector Search**: `ix_embeddings_vector_hnsw` (`USING hnsw (embedding vector_cosine_ops)`) trên bảng `embeddings` (`VECTOR(768)`).
- **Full-Text Search**: `ix_document_chunks_content_fts_gin` (`USING gin (to_tsvector('simple', coalesce(content, '')))`) tại migration `0004_fts_tsvector_gin`.
- **Trigram Search**: `ix_document_chunks_content_trgm` (`USING gin (content gin_trgm_ops)`) tại migration `0003_vector_indexes_and_rls`.
- **Pool Safety**: `get_db()` luôn gọi `reset_tenant_context(session)` (`set_config('app.current_tenant_id', '', true)`) trong `finally:` trước khi trả connection về pool.
