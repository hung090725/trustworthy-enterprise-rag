"""Add persistent auth_sessions, auth_login_attempts, and api_rate_limits tables.

Revision ID: 0008_auth_persistence_tables
Revises: 0007_hnsw_chunks_and_revoked
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008_auth_persistence_tables"
down_revision: str | None = "0007_hnsw_chunks_and_revoked"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS auth_sessions (
            session_id VARCHAR(64) PRIMARY KEY,
            user_id VARCHAR(64) NOT NULL,
            tenant_id VARCHAR(64) NOT NULL,
            role VARCHAR(64) NOT NULL,
            jti VARCHAR(64) NOT NULL,
            issued_at BIGINT NOT NULL,
            expires_at BIGINT NOT NULL
        )
        """
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_auth_sessions_user_tenant ON auth_sessions (user_id, tenant_id)"
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS auth_login_attempts (
            subject_key VARCHAR(255) PRIMARY KEY,
            failure_count INTEGER NOT NULL DEFAULT 0,
            window_started_at DOUBLE PRECISION NOT NULL,
            locked_until DOUBLE PRECISION
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS api_rate_limits (
            rate_key VARCHAR(255) PRIMARY KEY,
            hit_count INTEGER NOT NULL DEFAULT 0,
            window_started_at DOUBLE PRECISION NOT NULL
        )
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_app_user') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE auth_sessions TO rag_app_user;
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE auth_login_attempts TO rag_app_user;
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE api_rate_limits TO rag_app_user;
            END IF;
        END
        $$;
        """
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS api_rate_limits")
    op.execute("DROP TABLE IF EXISTS auth_login_attempts")
    op.execute("DROP TABLE IF EXISTS auth_sessions")
