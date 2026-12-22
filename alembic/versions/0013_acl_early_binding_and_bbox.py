"""Add early-binding ACL principals (GIN), BBox provenance JSONB, parent section text, and immutable metadata_hash trigger."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0013_acl_early_binding_bbox"
down_revision = "0012_hyper_scale_halfvec"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"

    acl_type = postgresql.ARRAY(sa.Text()) if is_pg else sa.JSON()
    bbox_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()

    op.add_column("document_chunks", sa.Column("acl_principals", acl_type, nullable=True))
    op.add_column(
        "document_chunks",
        sa.Column("acl_version", sa.BigInteger(), nullable=False, server_default="1"),
    )
    op.add_column("document_chunks", sa.Column("bbox_json", bbox_type, nullable=True))
    op.add_column("document_chunks", sa.Column("parent_section_text", sa.Text(), nullable=True))
    op.add_column("document_chunks", sa.Column("metadata_hash", sa.String(length=64), nullable=True))

    if is_pg:
        op.execute(
            sa.text(
                "CREATE INDEX IF NOT EXISTS ix_document_chunks_acl_principals_gin "
                "ON document_chunks USING gin (acl_principals)"
            )
        )
        # OWASP AISVS 8.1.2: once metadata_hash is frozen on a chunk, reject silent tampering
        op.execute(
            sa.text(
                """
                CREATE OR REPLACE FUNCTION prevent_frozen_metadata_hash_mutation()
                RETURNS TRIGGER AS $$
                BEGIN
                    IF OLD.metadata_hash IS NOT NULL
                       AND NEW.metadata_hash IS DISTINCT FROM OLD.metadata_hash THEN
                        RAISE EXCEPTION 'OWASP AISVS 8.1.2 violation: metadata_hash is immutable once frozen.';
                    END IF;
                    RETURN NEW;
                END;
                $$ LANGUAGE plpgsql;

                DROP TRIGGER IF EXISTS trg_document_chunks_immutable_metadata ON document_chunks;
                CREATE TRIGGER trg_document_chunks_immutable_metadata
                BEFORE UPDATE ON document_chunks
                FOR EACH ROW EXECUTE FUNCTION prevent_frozen_metadata_hash_mutation();
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP TRIGGER IF EXISTS trg_document_chunks_immutable_metadata ON document_chunks"))
        op.execute(sa.text("DROP FUNCTION IF EXISTS prevent_frozen_metadata_hash_mutation()"))
        op.execute(sa.text("DROP INDEX IF EXISTS ix_document_chunks_acl_principals_gin"))

    op.drop_column("document_chunks", "metadata_hash")
    op.drop_column("document_chunks", "parent_section_text")
    op.drop_column("document_chunks", "bbox_json")
    op.drop_column("document_chunks", "acl_version")
    op.drop_column("document_chunks", "acl_principals")
