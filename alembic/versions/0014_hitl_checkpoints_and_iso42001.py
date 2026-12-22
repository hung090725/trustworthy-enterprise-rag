"""Add durable LangGraph checkpoints, HITL review inbox, ISO/IEC 42001 AI inventory, and DPIA/Consent records with FORCE RLS."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0014_hitl_iso42001"
down_revision = "0013_acl_early_binding_bbox"
branch_labels = None
depends_on = None

_NEW_RLS_TABLES = (
    "langgraph_checkpoints",
    "hitl_review_requests",
    "iso42001_ai_inventory",
    "dpia_consent_records",
)


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()
    uuid_type = postgresql.UUID(as_uuid=True) if is_pg else sa.String(length=36)

    op.create_table(
        "langgraph_checkpoints",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("tenant_id", uuid_type, nullable=False, index=True),
        sa.Column("thread_id", sa.String(length=128), nullable=False, index=True),
        sa.Column("checkpoint_ns", sa.String(length=128), nullable=False, server_default="default"),
        sa.Column("checkpoint_id", sa.String(length=128), nullable=False),
        sa.Column("parent_checkpoint_id", sa.String(length=128), nullable=True),
        sa.Column("state_json", json_type, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "hitl_review_requests",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("tenant_id", uuid_type, nullable=False, index=True),
        sa.Column("requester_user_id", sa.String(length=128), nullable=False),
        sa.Column("tool_name", sa.String(length=128), nullable=False),
        sa.Column("risk_tier", sa.String(length=32), nullable=False, server_default="ask"),
        sa.Column("payload_json", json_type, nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending_approval"),
        sa.Column("reviewer_user_id", sa.String(length=128), nullable=True),
        sa.Column("decision_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.create_table(
        "iso42001_ai_inventory",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("tenant_id", uuid_type, nullable=False, index=True),
        sa.Column("system_name", sa.String(length=200), nullable=False),
        sa.Column("model_provider", sa.String(length=100), nullable=False),
        sa.Column("model_version", sa.String(length=128), nullable=False),
        sa.Column("risk_classification", sa.String(length=64), nullable=False, server_default="limited_risk"),
        sa.Column("owner_email", sa.String(length=255), nullable=False),
        sa.Column("data_residency_region", sa.String(length=64), nullable=False, server_default="VN"),
        sa.Column("compliance_controls_json", json_type, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "dpia_consent_records",
        sa.Column("id", uuid_type, primary_key=True),
        sa.Column("tenant_id", uuid_type, nullable=False, index=True),
        sa.Column("subject_identifier_hash", sa.String(length=64), nullable=False, index=True),
        sa.Column("legal_basis", sa.String(length=128), nullable=False, server_default="Law_91_2025_QH15_Consent"),
        sa.Column("purpose", sa.String(length=255), nullable=False),
        sa.Column("consent_granted", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("dpia_reference_code", sa.String(length=128), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )

    if is_pg:
        for tbl in _NEW_RLS_TABLES:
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


def downgrade() -> None:
    for tbl in reversed(_NEW_RLS_TABLES):
        op.drop_table(tbl)
