"""Add temporal policy validity fields to documents and Knowledge Graph tables with FORCE RLS."""

from alembic import op
import sqlalchemy as sa

revision = "0011_temporal_policy_and_kg"
down_revision = "0010_expand_user_roles_check"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True))
    op.add_column("documents", sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "documents",
        sa.Column(
            "supersedes_document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    op.create_table(
        "kg_entities",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("entity_type", sa.String(length=48), nullable=False),
        sa.Column("canonical_name", sa.String(length=200), nullable=False),
        sa.Column("source_document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.UniqueConstraint("tenant_id", "entity_type", "canonical_name", name="uq_kg_entity_tenant_type_name"),
    )
    op.create_index("ix_kg_entities_tenant_type", "kg_entities", ["tenant_id", "entity_type"])

    op.create_table(
        "kg_edges",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("tenant_id", sa.Uuid(), sa.ForeignKey("tenants.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_entity_id", sa.Uuid(), sa.ForeignKey("kg_entities.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_type", sa.String(length=64), nullable=False),
        sa.Column("target_entity_id", sa.Uuid(), sa.ForeignKey("kg_entities.id", ondelete="CASCADE"), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_kg_edges_tenant_src", "kg_edges", ["tenant_id", "source_entity_id"])
    op.create_index("ix_kg_edges_tenant_dst", "kg_edges", ["tenant_id", "target_entity_id"])

    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for tbl in ("kg_entities", "kg_edges"):
            op.execute(sa.text(f"ALTER TABLE {tbl} ENABLE ROW LEVEL SECURITY"))
            op.execute(sa.text(f"ALTER TABLE {tbl} FORCE ROW LEVEL SECURITY"))
            op.execute(
                sa.text(
                    f"CREATE POLICY {tbl}_tenant_isolation ON {tbl} "
                    "USING (tenant_id::text = current_setting('app.current_tenant_id', true)) "
                    "WITH CHECK (tenant_id::text = current_setting('app.current_tenant_id', true))"
                )
            )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        for tbl in ("kg_edges", "kg_entities"):
            op.execute(sa.text(f"DROP POLICY IF EXISTS {tbl}_tenant_isolation ON {tbl}"))
    op.drop_table("kg_edges")
    op.drop_table("kg_entities")
    op.drop_column("documents", "supersedes_document_id")
    op.drop_column("documents", "effective_to")
    op.drop_column("documents", "effective_from")
