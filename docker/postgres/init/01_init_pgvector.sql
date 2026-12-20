-- Initialize required PostgreSQL extensions for Trustworthy Enterprise RAG Platform.
-- Executed automatically once on fresh container volume creation.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
