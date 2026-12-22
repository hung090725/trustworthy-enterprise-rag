"""Tests for Next-Gen Knowledge Architecture: Hybrid GraphRAG, Parent-Child Chunking, Temporal RAG, Governed SQL."""

from datetime import datetime, timedelta, timezone
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import AuthorizationError
from app.db.models import Base, Tenant
from app.ingestion.chunker import build_parent_child_chunks
from app.rag.temporal import evaluate_document_freshness
from app.rag.text_to_sql import execute_governed_sql, validate_readonly_sql
from app.retrieval.graph_rag import KnowledgeGraphStore, knowledge_graph_store
from main import app


def test_hybrid_graphrag_multi_hop_impact_traversal():
    kg = KnowledgeGraphStore()
    added = kg.extract_and_index_from_text(
        tenant_id="t-graph",
        source_file="security_hr.txt",
        text=(
            "Quy định bảo mật dữ liệu nhân sự áp dụng cho khối IT và khối Sales. "
            "Mọi thay đổi liên quan đến quy trình cấp phát VPN và quy trình onboarding khách hàng."
        ),
    )
    assert added >= 2
    res = kg.traverse_impact(tenant_id="t-graph", start_query="quy định bảo mật dữ liệu nhân sự", max_hops=3)
    assert len(res["multi_hop_paths"]) >= 2
    names = {e["name"].lower() for e in res["impacted_entities"]}
    assert "it" in names or "sales" in names


def test_parent_child_contextual_chunking_keeps_header_and_parent_section():
    text = (
        "# Điều 1: Chính sách nghỉ phép\n"
        + ("Nhân viên chính thức được hưởng 12 ngày nghỉ phép năm có nguyên lương. " * 10)
        + "\n# Điều 2: Nghỉ ốm\n"
        + ("Nghỉ ốm có giấy xác nhận của cơ sở y tế được hưởng chế độ BHXH theo quy định. " * 10)
    )
    chunks = build_parent_child_chunks(text, "policy_2026.md", parent_size=600, child_size=240, child_overlap=30)
    assert len(chunks) >= 2
    assert chunks[0].contextual_child_content.startswith("[Tài liệu: policy_2026.md | Mục:")
    assert len(chunks[0].raw_child_content) <= 240
    assert len(chunks[0].parent_content) >= len(chunks[0].raw_child_content)


def test_temporal_policy_freshness_and_staleness_warnings():
    now = datetime.now(timezone.utc)
    active = evaluate_document_freshness(
        effective_from=now - timedelta(days=30),
        effective_to=now + timedelta(days=30),
        as_of=now,
    )
    assert active.status == "active"
    assert active.staleness_warning is None

    expired = evaluate_document_freshness(
        effective_to=now - timedelta(days=1),
        as_of=now,
    )
    assert expired.status == "expired"
    assert "hết hiệu lực" in expired.staleness_warning

    superseded = evaluate_document_freshness(is_superseded=True, as_of=now)
    assert superseded.status == "superseded"


def test_governed_text_to_sql_sandbox_blocks_mutations_and_executes_readonly_select():
    for bad_sql in [
        "DELETE FROM documents",
        "SELECT 1; DROP TABLE users",
        "SELECT * FROM users -- bypass",
        "SELECT pg_sleep(5)",
        "UPDATE tenants SET name = 'hacked'",
    ]:
        with pytest.raises(AuthorizationError):
            validate_readonly_sql(bad_sql)

    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    tid = uuid.uuid4()
    with SessionLocal() as session:
        session.add(Tenant(id=tid, slug="sql-corp", name="SQL Corp"))
        session.commit()
        res = execute_governed_sql(session, tenant_id=str(tid), sql="SELECT slug, name FROM tenants")
        assert res["row_count"] == 1
        assert res["rows"][0]["slug"] == "sql-corp"


def test_graph_and_sql_api_endpoints():
    knowledge_graph_store.add_relation(
        tenant_id="tenant-abc-demo",
        source_type="policy",
        source_name="Bảo mật HR",
        relation_type="applies_to",
        target_type="department",
        target_name="IT",
    )
    client = TestClient(app)
    g_res = client.post(
        "/api/v1/rag/graph/query",
        json={"query": "Bảo mật HR", "max_hops": 2},
    )
    assert g_res.status_code == 200
    assert len(g_res.json()["multi_hop_paths"]) >= 1

    sql_res = client.post(
        "/api/v1/rag/sql/query",
        headers={"X-Demo-Role": "admin"},
        json={"sql": "SELECT 1 AS ok", "max_rows": 10},
    )
    assert sql_res.status_code == 200
    assert sql_res.json()["validated_readonly"] is True
