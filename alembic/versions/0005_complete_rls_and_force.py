"""Phase 8 Critical Fix: Complete RLS policies & FORCE ROW LEVEL SECURITY across all tenant tables.

Revision ID: 0005_complete_rls_and_force
Revises: 0004_fts_tsvector_gin
Create Date: 2026-12-21
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005_complete_rls_and_force"
down_revision: str | None = "0004_fts_tsvector_gin"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_SCOPED_TABLES_0001 = (
    "users",
    "documents",
    "document_chunks",
    "document_access_grants",
    "audit_logs",
)

_TENANT_SCOPED_TABLES_0003 = (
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
    # 1. Add RLS + FORCE ROW LEVEL SECURITY to core tables from 0001_initial_pgvector_schema.
    for table_name in _TENANT_SCOPED_TABLES_0001:
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")
        op.execute(f"DROP POLICY IF EXISTS {table_name}_tenant_isolation ON {table_name}")
        op.execute(
            f"CREATE POLICY {table_name}_tenant_isolation ON {table_name} "
            "USING (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid) "
            "WITH CHECK (tenant_id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)"
        )

    # 2. Protect tenants table: allow slug lookup only when tenant context is unset, enforce strict match once bound.
    op.execute("ALTER TABLE tenants ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants FORCE ROW LEVEL SECURITY")
    op.execute("DROP POLICY IF EXISTS tenants_isolation ON tenants")
    op.execute(
        "CREATE POLICY tenants_isolation ON tenants "
        "FOR SELECT "
        "USING ("
        "NULLIF(current_setting('app.current_tenant_id', true), '') IS NULL "
        "OR id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid"
        ")"
    )
    op.execute("DROP POLICY IF EXISTS tenants_write_isolation ON tenants")
    op.execute(
        "CREATE POLICY tenants_write_isolation ON tenants "
        "FOR ALL "
        "USING (id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid) "
        "WITH CHECK (id = NULLIF(current_setting('app.current_tenant_id', true), '')::uuid)"
    )

    # 3. Enforce FORCE ROW LEVEL SECURITY on all tables from 0003 so table owners cannot bypass RLS.
    for table_name in _TENANT_SCOPED_TABLES_0003:
        op.execute(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY")


def downgrade() -> None:
    for table_name in reversed(_TENANT_SCOPED_TABLES_0003):
        op.execute(f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY")

    op.execute("DROP POLICY IF EXISTS tenants_write_isolation ON tenants")
    op.execute("DROP POLICY IF EXISTS tenants_isolation ON tenants")
    op.execute("ALTER TABLE tenants NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE tenants DISABLE ROW LEVEL SECURITY")

    for table_name in reversed(_TENANT_SCOPED_TABLES_0001):
        op.execute(f"DROP POLICY IF EXISTS {table_name}_tenant_isolation ON {table_name}")
        op.execute(f"ALTER TABLE {table_name} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table_name} DISABLE ROW LEVEL SECURITY")
