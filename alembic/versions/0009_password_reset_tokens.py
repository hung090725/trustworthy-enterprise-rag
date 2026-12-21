"""Add persistent password_reset_tokens table for single-use DB-backed password resets.

Revision ID: 0009_password_reset_tokens
Revises: 0008_auth_persistence_tables
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009_password_reset_tokens"
down_revision: str | None = "0008_auth_persistence_tables"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS password_reset_tokens (
            token_digest VARCHAR(64) PRIMARY KEY,
            user_id VARCHAR(64) NOT NULL,
            tenant_id VARCHAR(64) NOT NULL,
            expires_at BIGINT NOT NULL,
            used BOOLEAN NOT NULL DEFAULT FALSE
        )
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_app_user') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE password_reset_tokens TO rag_app_user;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS password_reset_tokens")
