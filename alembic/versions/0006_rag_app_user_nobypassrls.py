"""Create least-privilege NOBYPASSRLS application role rag_app_user for strict RLS enforcement.

Revision ID: 0006_rag_app_user_nobypassrls
Revises: 0005_complete_rls_and_force
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006_rag_app_user_nobypassrls"
down_revision: str | None = "0005_complete_rls_and_force"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_app_user') THEN
                CREATE ROLE rag_app_user NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
            ELSE
                ALTER ROLE rag_app_user NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
            END IF;
        END
        $$;
        """
    )
    op.execute("GRANT USAGE ON SCHEMA public TO rag_app_user")
    op.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO rag_app_user")
    op.execute("GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO rag_app_user")
    op.execute("GRANT rag_app_user TO CURRENT_USER")


def downgrade() -> None:
    op.execute("REVOKE ALL PRIVILEGES ON ALL TABLES IN SCHEMA public FROM rag_app_user")
    op.execute("REVOKE USAGE ON SCHEMA public FROM rag_app_user")
