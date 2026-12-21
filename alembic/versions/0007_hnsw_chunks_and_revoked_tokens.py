"""Add HNSW index on document_chunks.embedding and persistent revoked_tokens table.

Revision ID: 0007_hnsw_chunks_and_revoked
Revises: 0006_rag_app_user_nobypassrls
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007_hnsw_chunks_and_revoked"
down_revision: str | None = "0006_rag_app_user_nobypassrls"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw "
        "ON document_chunks USING hnsw (embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 64)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS revoked_tokens (
            jti VARCHAR(64) PRIMARY KEY,
            expires_at INTEGER NOT NULL,
            revoked_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_app_user') THEN
                GRANT SELECT, INSERT, DELETE ON TABLE revoked_tokens TO rag_app_user;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS revoked_tokens")
    op.execute("DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw")
