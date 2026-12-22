"""Optional pgvector halfvec HNSW index for hyper-scale memory efficiency."""

from alembic import op
import sqlalchemy as sa

revision = "0012_hyper_scale_halfvec_and_events"
down_revision = "0011_temporal_policy_and_kg"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        # pgvector >= 0.7.0 supports halfvec; guard safely for older pgvector builds.
        op.execute(
            sa.text(
                """
                DO $$
                BEGIN
                    EXECUTE 'CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_halfvec_hnsw
                             ON document_chunks USING hnsw ((embedding::halfvec(768)) halfvec_cosine_ops)
                             WITH (m = 16, ef_construction = 64)';
                EXCEPTION WHEN OTHERS THEN
                    RAISE NOTICE 'halfvec HNSW index skipped (requires pgvector >= 0.7.0)';
                END $$;
                """
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(sa.text("DROP INDEX IF EXISTS ix_document_chunks_embedding_halfvec_hnsw"))
