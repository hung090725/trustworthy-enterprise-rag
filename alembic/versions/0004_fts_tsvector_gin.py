"""Phase 6 PostgreSQL Full-Text Search (tsvector + GIN) index on document_chunks.

Revision ID: 0004_fts_tsvector_gin
Revises: 0003_vector_indexes_and_rls
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0004_fts_tsvector_gin"
down_revision: str | None = "0003_vector_indexes_and_rls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_document_chunks_content_fts_gin "
        "ON document_chunks USING gin (to_tsvector('simple', coalesce(content, '')))"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_content_fts_gin")
