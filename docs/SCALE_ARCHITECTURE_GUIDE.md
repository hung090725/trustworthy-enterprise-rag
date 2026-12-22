# Kiến trúc Chịu tải cao — Giai đoạn 3 (Valkey/Redis + Celery Worker + MinIO S3 + PgBouncer)

## 1. Sơ đồ Kiến trúc Tổng thể

```mermaid
flowchart LR
    Clients["Web Portal / Embed Widget / Slack · Teams · Zalo"] --> LB["Load Balancer / Reverse Proxy"]
    LB --> API1["FastAPI API Replica 1 (SSE + Auth)"]
    LB --> API2["FastAPI API Replica N (SSE + Auth)"]

    API1 --> Valkey[("Valkey / Redis\nRate Limit · Lockout · Cache · Queue")]
    API2 --> Valkey

    API1 --> MinIO[("MinIO / S3 Object Storage\nRaw Uploads (SigV4)")]
    API2 --> MinIO

    Valkey --> Worker1["Celery / Distributed Worker 1"]
    Valkey --> Worker2["Celery / Distributed Worker N"]
    MinIO --> Worker1
    MinIO --> Worker2

    API1 --> PgBouncer["PgBouncer (Transaction Pool)"]
    API2 --> PgBouncer
    Worker1 --> PgBouncer
    Worker2 --> PgBouncer

    PgBouncer --> PGPrimary[("PostgreSQL 16 + pgvector\nPrimary (Writes · RLS · HNSW)")]
    PGPrimary --> PGReplica[("PostgreSQL Read Replica\n(RAG Hybrid Retrieval Reads)")]
```

## 2. Vai trò từng thành phần chịu tải
1. **Valkey / Redis (`app/core/distributed_store.py`)**:
   - Đồng bộ `ApiRateLimiter`, `LoginProtectionGuard`, `TenantScopedAnswerCache` (có `bump_tenant_version` vô hiệu hóa cache O(1) toàn cụm) và hàng đợi `ingestion:queue`.
2. **MinIO / S3 (`app/ingestion/object_storage.py`)**:
   - Lưu tệp gốc ngoài RAM/đĩa cục bộ của API container bằng AWS Signature V4 (`LocalObjectStorage` ↔ `S3ObjectStorage`).
3. **Celery / Distributed Workers (`app/tasks/celery_app.py`, `app/tasks/ingestion.py`, `app/ingestion/worker.py`)**:
   - Tách riêng tác vụ nặng (PDF/DOCX/XLSX parsing, Gemini Vision OCR, batch embedding 32 chunks/batch) khỏi tiến trình phục vụ HTTP/SSE.
4. **PgBouncer + Read Replica + HASH Partitioning (`app/db/session.py`, `docker/pgbouncer/pgbouncer.ini`, `docker/postgres/partition_document_chunks_hash.sql`)**:
   - `DB_USE_PGBOUNCER=true` bật `NullPool` + tắt prepared statements cho transaction pooling hàng nghìn kết nối.
   - `DATABASE_READ_URL` tách truy vấn đọc RAG sang Read Replica.

## 3. Lệnh khởi chạy Stack Docker phân tán
```bash
# Chạy toàn bộ API + PostgreSQL + Valkey + MinIO + PgBouncer + Worker
docker compose --profile app --profile scale up --build -d

# Hoặc chạy với Celery Worker (sau khi cài requirements-scale.txt vào image)
docker compose --profile app --profile scale --profile celery up --build -d
```
