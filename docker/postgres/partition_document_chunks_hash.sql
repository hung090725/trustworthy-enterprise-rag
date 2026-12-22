-- Hash-Partitioning Blueprint for document_chunks at Multi-Million Chunk Scale
-- Partitioning by tenant_id ensures PostgreSQL partition pruning isolates large tenants
-- and keeps per-partition HNSW / GIN indexes compact in RAM.

CREATE TABLE IF NOT EXISTS document_chunks_partitioned (
    id UUID NOT NULL,
    tenant_id UUID NOT NULL,
    document_id UUID NOT NULL,
    document_version_id UUID NOT NULL,
    chunk_index INTEGER NOT NULL,
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0,
    start_position INTEGER NOT NULL DEFAULT 0,
    end_position INTEGER NOT NULL DEFAULT 0,
    page_number INTEGER,
    section TEXT,
    content_hash VARCHAR(64) NOT NULL,
    embedding vector(768),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, id)
) PARTITION BY HASH (tenant_id);

-- Create 8 hash partitions (adjust modulus to 16/32/64 based on total chunk volume)
CREATE TABLE IF NOT EXISTS document_chunks_p0 PARTITION OF document_chunks_partitioned FOR VALUES WITH (MODULUS 8, REMAINDER 0);
CREATE TABLE IF NOT EXISTS document_chunks_p1 PARTITION OF document_chunks_partitioned FOR VALUES WITH (MODULUS 8, REMAINDER 1);
CREATE TABLE IF NOT EXISTS document_chunks_p2 PARTITION OF document_chunks_partitioned FOR VALUES WITH (MODULUS 8, REMAINDER 2);
CREATE TABLE IF NOT EXISTS document_chunks_p3 PARTITION OF document_chunks_partitioned FOR VALUES WITH (MODULUS 8, REMAINDER 3);
CREATE TABLE IF NOT EXISTS document_chunks_p4 PARTITION OF document_chunks_partitioned FOR VALUES WITH (MODULUS 8, REMAINDER 4);
CREATE TABLE IF NOT EXISTS document_chunks_p5 PARTITION OF document_chunks_partitioned FOR VALUES WITH (MODULUS 8, REMAINDER 5);
CREATE TABLE IF NOT EXISTS document_chunks_p6 PARTITION OF document_chunks_partitioned FOR VALUES WITH (MODULUS 8, REMAINDER 6);
CREATE TABLE IF NOT EXISTS document_chunks_p7 PARTITION OF document_chunks_partitioned FOR VALUES WITH (MODULUS 8, REMAINDER 7);

CREATE INDEX IF NOT EXISTS ix_chunks_part_tenant_doc
    ON document_chunks_partitioned (tenant_id, document_id, chunk_index);

CREATE INDEX IF NOT EXISTS ix_chunks_part_fts
    ON document_chunks_partitioned USING gin (to_tsvector('simple', coalesce(content, '')));
