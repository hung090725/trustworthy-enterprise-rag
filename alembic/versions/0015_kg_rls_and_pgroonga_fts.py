"""Add KG ACL principals + FORCE RLS, rag_readonly_user role, and optional Apache AGE / PGroonga CJK-VI FTS."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0015_kg_rls_pgroonga"
down_revision = "0014_hitl_iso42001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    acl_type = postgresql.ARRAY(sa.Text()) if is_pg else sa.JSON()

    op.add_column("kg_entities", sa.Column("acl_principals", acl_type, nullable=True))
    op.add_column("kg_edges", sa.Column("acl_principals", acl_type, nullable=True))

    if is_pg:
        for tbl in ("kg_entities", "kg_edges"):
            op.execute(
                sa.text(f"CREATE INDEX IF NOT EXISTS ix_{tbl}_acl_principals_gin ON {tbl} USING gin (acl_principals)")
            )
            op.execute(sa.text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY"))
            op.execute(sa.text(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY"))
            op.execute(
                sa.text(
                    f"DROP POLICY IF EXISTS tenant_isolation_{tbl} ON {tbl}; "
                    f"CREATE POLICY tenant_isolation_{tbl} ON {tbl} "
                    f"USING (tenant_id::text = current_setting('app.current_tenant_id', true)) "
                    f"WITH CHECK (tenant_id::text = current_setting('app.current_tenant_id', true));"
                )
            )

        # Dedicated SELECT-only NOBYPASSRLS role for Text-to-SQL branch
        op.execute(
            sa.text(
                """
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'rag_readonly_user') THEN
                        CREATE ROLE rag_readonly_user NOLOGIN NOBYPASSRLS;
                    END IF;
                    GRANT USAGE ON SCHEMA public TO rag_readonly_user;
                    GRANT SELECT ON ALL TABLES IN SCHEMA public TO rag_readonly_user;
                EXCEPTION WHEN insufficient_privilege THEN
                    RAISE NOTICE 'rag_readonly_user creation skipped due to insufficient privileges.';
                END $$;
                """
            )
        )

        # Optional Japanese/Vietnamese CJK FTS (PGroonga / pg_bigm) & Apache AGE graph extension
        op.execute(
            sa.text(
                """
                DO $$
                BEGIN
                    IF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'pgroonga') THEN
                        CREATE EXTENSION IF NOT EXISTS pgroonga;
                        EXECUTE 'CREATE INDEX IF NOT EXISTS ix_document_chunks_content_pgroonga
                                 ON document_chunks USING pgroonga (content)';
                    ELSIF EXISTS (SELECT 1 FROM pg_available_extensions WHERE name = 'pg_bigm') THEN
                        CREATE EXTENSION IF NOT EXISTS pg_bigm;
                        EXECUTE 'CREATE INDEX IF NOT EXISTS ix_document_chunks_content_pgbigm
                                 ON document_chunks USING gin (content gin_bigm_ops)';
                    END IF;
                EXCEPTION WHEN OTHERS THEN
                    RAISE NOTICE 'Optional PGroonga/pg_bigm index skipped on standard PostgreSQL build.';
                END $$;
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP INDEX IF EXISTS ix_document_chunks_content_pgroonga"))
        op.execute(sa.text("DROP INDEX IF EXISTS ix_document_chunks_content_pgbigm"))
        for tbl in ("kg_edges", "kg_entities"):
            op.execute(sa.text(f"DROP INDEX IF EXISTS ix_{tbl}_acl_principals_gin"))

    op.drop_column("kg_edges", "acl_principals")
    op.drop_column("kg_entities", "acl_principals")
