# PostgreSQL / pgvector Scale & Partitioning Plan

## 1. Do Not Run Direct In-Place Partition Conversion on Live `document_chunks`
The current `document_chunks` table uses a single-column UUID primary key and has dependent foreign keys. PostgreSQL requires every unique constraint / primary key on a partitioned table to include the partition key (`tenant_id`).

## 2. Phase A — Measure Before Partitioning
Benchmark on staging with representative tenant skew and millions of chunks:

```sql
EXPLAIN (ANALYZE, BUFFERS, WAL, SETTINGS)
SELECT id, content
FROM document_chunks
WHERE tenant_id = '00000000-0000-0000-0000-000000000001'
ORDER BY embedding <=> '[...]'::vector
LIMIT 12;
```

Measure p50/p95/p99 latency, buffers read, HNSW recall (`hnsw.ef_search`), index build time, and autovacuum overhead before cutting over.

## 3. Phase B — Shadow-Table Migration (`PARTITION BY HASH (tenant_id)`)
Use [docker/postgres/partition_document_chunks_hash.sql](../docker/postgres/partition_document_chunks_hash.sql) to provision `document_chunks_partitioned` with composite `(tenant_id, id)` primary key, per-partition HNSW/GIN indexes, dual-write/backfill, and cross-tenant RLS verification before cutover.

## 4. PgBouncer & Read Replica
- Set `DB_USE_PGBOUNCER=true` when routing through PgBouncer in `transaction` pool mode (`NullPool` + disabled server-side prepared statements in `app/db/session.py`).
- Set `DATABASE_READ_URL` to route read-heavy RAG retrieval (`get_read_session_factory()`) to a Read Replica after verifying replication lag and `SET LOCAL ROLE rag_app_user` RLS behavior.
