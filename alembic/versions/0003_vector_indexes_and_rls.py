"""Phase 3 index migration (HNSW vector + pg_trgm GIN) and RLS on new tenant tables.

Revision ID: 0003_vector_indexes_and_rls
Revises: 0002_enterprise_schema_expansion
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003_vector_indexes_and_rls"
down_revision: str | None = "0002_enterprise_schema_expansion"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RLS_TABLES = (
    "departments",
    "roles",
    "user_roles",
    "role_permissions",
    "document_versions",
    "embeddings",
    "document_tags",
    "ingestion_jobs",
    "conversations",
    "messages",
    "citations",
    "feedback",
    "evaluation_datasets",
    "evaluation_cases",
    "evaluation_runs",
    "evaluation_results",
)


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_embeddings_vector_hnsw "
        "ON embeddings USING hnsw (embedding vector_cosine_ops)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_document_chunks_content_trgm "
        "ON document_chunks USING gin (content gin_trgm_ops)"
    )

    for table_name in _RLS_TABLES:
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table_name}_tenant_isolation ON {table_name} "
            "USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)"
        )


def downgrade() -> None:
    for table_name in reversed(_RLS_TABLES):
        op.execute(f"DROP POLICY IF EXISTS {table_name}_tenant_isolation ON {table_name}")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY")

    op.execute("DROP INDEX IF EXISTS ix_document_chunks_content_trgm")
    op.execute("DROP INDEX IF EXISTS ix_embeddings_vector_hnsw")
