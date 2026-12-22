"""Tests for Hyper-Scale PostgreSQL + pgvector hardening:
- RLS Starvation guard (max_scan_tuples=100000) & Partial Tenant HNSW DDL
- halfvec FP16 quantization & ~49.5% memory savings
- PgBouncer Transaction Pooling set_config(..., true) + acl_groups + rag_readonly_user
- Linear 15-migration Alembic chain (0001 -> 0015) + real upgrade/downgrade execution of 0013..0015
- pgBackRest AES-256 PITR config & weekly verify-drill script
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from alembic.config import Config as AlembicConfig
import pytest
from sqlalchemy import create_engine, inspect

from app.core.config import settings
from app.db.models import Base
from app.db.session import set_tenant_context
from app.db.vector_utils import (
    build_partial_tenant_hnsw_index_sql,
    estimate_halfvec_memory_savings,
    quantize_to_fp16,
)

ROOT = Path(__file__).resolve().parent.parent


def test_rls_starvation_defaults_halfvec_quantization_and_partial_tenant_hnsw_ddl():
    assert settings.pgvector_hnsw_ef_search >= 100
    assert settings.pgvector_hnsw_iterative_scan == "relaxed_order"
    assert settings.pgvector_hnsw_max_scan_tuples >= 100000

    q = quantize_to_fp16([0.123456789, -0.987654321, 999999.0])
    assert abs(q[0] - 0.123456789) < 1e-3
    assert q[2] == 65504.0  # IEEE-754 binary16 finite clamp

    mem = estimate_halfvec_memory_savings(1_000_000, dimension=1024)
    assert 48.0 <= mem["ram_savings_pct"] <= 51.0

    ddl = build_partial_tenant_hnsw_index_sql("5c09893a-62c3-4170-99c2-6c8266770dc9", dimension=1024, use_halfvec=True)
    assert "CREATE INDEX CONCURRENTLY IF NOT EXISTS" in ddl
    assert "halfvec(1024)" in ddl
    assert "WHERE tenant_id = '5c09893a-62c3-4170-99c2-6c8266770dc9'::uuid" in ddl

    with pytest.raises(ValueError):
        build_partial_tenant_hnsw_index_sql("bad'; DROP TABLE users;--")


def test_pgbouncer_transaction_local_set_config_and_readonly_role():
    mock_session = MagicMock()
    mock_bind = MagicMock()
    mock_bind.dialect.name = "postgresql"
    mock_session.get_bind.return_value = mock_bind
    mock_session.execute.return_value.scalar_one_or_none.return_value = 1

    set_tenant_context(
        mock_session,
        "tenant-odc-jp",
        acl_groups=("dept:engineering", "role:qa"),
        readonly=True,
    )
    executed_sql = [str(call.args[0]) for call in mock_session.execute.call_args_list]
    assert any("set_config('app.current_tenant_id', :tenant_id, true)" in s for s in executed_sql)
    assert any("set_config('app.current_acl_groups', :acl_groups, true)" in s for s in executed_sql)
    assert any("SET LOCAL ROLE rag_readonly_user" in s for s in executed_sql)


def test_alembic_15_migration_linear_chain_and_upgrade_downgrade_0013_to_0015():
    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["0015_kg_rls_pgroonga"]
    revs = list(script.walk_revisions())
    assert len(revs) == 15

    # Run actual upgrade() and downgrade() for 0013, 0014, 0015 against an in-memory SQLite engine
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)

    import importlib.util

    def _load_mod(filename: str):
        path = ROOT / "alembic" / "versions" / filename
        spec = importlib.util.spec_from_file_location(path.stem, path)
        mod = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(mod)
        return mod

    m13 = _load_mod("0013_acl_early_binding_and_bbox.py")
    m14 = _load_mod("0014_hitl_checkpoints_and_iso42001.py")
    m15 = _load_mod("0015_kg_rls_and_pgroonga_fts.py")

    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            m13.upgrade()
            m14.upgrade()
            m15.upgrade()

        insp = inspect(conn)
        chunk_cols = {c["name"] for c in insp.get_columns("document_chunks")}
        assert {"acl_principals", "acl_version", "bbox_json", "parent_section_text", "metadata_hash"}.issubset(chunk_cols)
        tables = set(insp.get_table_names())
        assert {
            "langgraph_checkpoints",
            "hitl_review_requests",
            "iso42001_ai_inventory",
            "dpia_consent_records",
        }.issubset(tables)
        assert "acl_principals" in {c["name"] for c in insp.get_columns("kg_entities")}
        assert "acl_principals" in {c["name"] for c in insp.get_columns("kg_edges")}

        with Operations.context(ctx):
            m15.downgrade()
            m14.downgrade()
            m13.downgrade()

        tables_after = set(inspect(conn).get_table_names())
        assert "iso42001_ai_inventory" not in tables_after


def test_pgbackrest_pitr_config_and_weekly_verify_drill_script():
    conf = (ROOT / "docker" / "pgbackrest" / "pgbackrest.conf").read_text(encoding="utf-8")
    assert "repo1-cipher-type=aes-256-cbc" in conf
    assert "archive-async=y" in conf
    assert "repo1-type=s3" in conf

    script = (ROOT / "scripts" / "pitr_backup_and_verify.sh").read_text(encoding="utf-8")
    assert "pgbackrest" in script
    assert "pg_verifybackup" in script
    assert "verify-drill" in script
