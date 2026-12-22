"""Tests for Enterprise Retrieval Hardening:
- Early-Binding ACL Security Trimming (Fail-Closed + GIN && SQL)
- 2-Phase Binary Quantization (POPCNT XOR 32x) -> halfvec(1024) Re-scoring
- Cross-Encoder Reranker 250ms Timeout & Circuit Breaker
- LightRAG Dual-Level Per-Hop ACL Re-Verification + Recursive CTE SQL
- Adversarial Hub Vector Black-Hole Scanner & Tenant Canary Leak Detector
- BU Embedding/Retrieval Benchmark Harness & Qwen3 English Instruction Formatter
"""

from __future__ import annotations

import pytest

from app.core.exceptions import AuthorizationError
from app.core.security import AuthenticatedUser
from app.retrieval.graph_rag import (
    KnowledgeGraphStore,
    TenantCanaryRegistry,
    build_postgres_recursive_cte_graph_sql,
    detect_adversarial_hub_vectors,
)
from app.retrieval.hybrid import (
    EvidenceCandidate,
    RetrievedEvidence,
    build_pgvector_hybrid_sql,
    resolve_server_acl_principals,
)
from app.retrieval.reranker import SUPPORTED_SELF_HOSTED_RERANKERS, CrossEncoderApiReranker
from app.retrieval.vector_quantization import (
    build_pgvector_binary_to_halfvec_sql,
    hamming_distance_popcnt,
    pack_binary_bitmask,
    two_phase_binary_to_halfvec_search,
)


def test_early_binding_acl_principals_fail_closed_and_gin_sql():
    user = AuthenticatedUser(
        user_id="u-dev-01",
        tenant_id="tenant-fpt",
        role="employee",
        department="engineering",
        project_tags=("odc-jp-01",),
    )
    principals = resolve_server_acl_principals(user, extra_groups=("entra:sg-ai-team",))
    assert "user:u-dev-01" in principals
    assert "dept:engineering" in principals
    assert "project:odc-jp-01" in principals
    assert "entra:sg-ai-team" in principals

    # Fail-Closed on missing tenant_id or user_id
    with pytest.raises(AuthorizationError):
        resolve_server_acl_principals(AuthenticatedUser(user_id="", tenant_id="tenant-fpt", role="viewer"))

    sql = build_pgvector_hybrid_sql(use_halfvec=True, embedding_dim=1024, use_early_binding_acl=True)
    assert sql.count("dc.acl_principals && CAST(:acl_principals AS text[])") == 2
    assert "halfvec(1024)" in sql


def test_two_phase_binary_popcnt_to_halfvec_1024_search_and_sql():
    m1 = pack_binary_bitmask([1.0, -1.0, 0.5, -0.2])
    m2 = pack_binary_bitmask([1.0, 1.0, 0.5, -0.2])
    assert hamming_distance_popcnt(m1, m2) == 1

    q = [1.0, 0.5, -0.5, 0.2]
    corpus = [
        ("c-exact", [1.0, 0.5, -0.5, 0.2]),
        ("c-opposite", [-1.0, -0.5, 0.5, -0.2]),
        ("c-partial", [1.0, -0.5, -0.5, 0.2]),
    ]
    hits = two_phase_binary_to_halfvec_search(query_vec=q, corpus=corpus, phase1_top_k=3, phase2_top_k=2)
    assert [h.item_id for h in hits] == ["c-exact", "c-partial"]

    sql = build_pgvector_binary_to_halfvec_sql(dimension=1024, phase1_limit=200, phase2_limit=40)
    assert "binary_quantize(embedding)::bit(1024)" in sql
    assert "halfvec(1024)" in sql
    assert "acl_principals && CAST(:acl_principals AS text[])" in sql
    assert "LIMIT 200" in sql and "LIMIT 40" in sql


def test_cross_encoder_reranker_250ms_timeout_and_circuit_breaker_fallback():
    assert "BAAI/bge-reranker-v2-m3" in SUPPORTED_SELF_HOSTED_RERANKERS
    assert "namdp-ptit/ViRanker" in SUPPORTED_SELF_HOSTED_RERANKERS

    class _AlwaysFailClient:
        def post(self, *_a, **_kw):
            raise TimeoutError("exceeded 250ms")

    reranker = CrossEncoderApiReranker(
        endpoint_url="http://127.0.0.1:8088/rerank",
        timeout_seconds=0.25,
        failure_threshold=2,
        cooldown_seconds=60.0,
        http_client=_AlwaysFailClient(),
    )
    assert reranker.timeout_seconds == 0.25
    cand = RetrievedEvidence(
        candidate=EvidenceCandidate("e1", "t1", "d1", "doc.txt", 0, "Chính sách nghỉ phép năm 12 ngày.", 0, 32),
        vector_score=0.9,
        lexical_score=0.8,
        rrf_score=0.015,
        rank=1,
    )
    # 2 consecutive failures must trip Circuit Breaker and still return fallback results cleanly
    assert len(reranker.rerank("nghỉ phép", [cand], top_k=1)) == 1
    assert reranker.is_circuit_open is False
    assert len(reranker.rerank("nghỉ phép", [cand], top_k=1)) == 1
    assert reranker.is_circuit_open is True


def test_lightrag_per_hop_acl_recursive_cte_hub_scanner_and_canary_registry():
    kg = KnowledgeGraphStore()
    kg.add_relation(
        tenant_id="t-odc",
        source_type="policy",
        source_name="Bảo mật HR",
        relation_type="applies_to",
        target_type="department",
        target_name="IT",
        acl_principals=("dept:it",),
    )
    kg.add_relation(
        tenant_id="t-odc",
        source_type="department",
        source_name="IT",
        relation_type="governs",
        target_type="process",
        target_name="Quy trình mật Lương",
        acl_principals=("dept:hr_secret",),
    )

    # Caller in dept:it sees hop 1, but hop 2 (dept:hr_secret) MUST be blocked per-hop!
    res = kg.traverse_dual_level_authorized(
        tenant_id="t-odc",
        start_query="Bảo mật HR",
        user_principals=("dept:it",),
        mode="hybrid",
        max_hops=3,
    )
    assert len(res["local_entities"]) == 1
    assert res["blocked_hops"] == 1
    assert all("Quy trình mật Lương" not in p for p in res["global_paths"])

    cte_sql = build_postgres_recursive_cte_graph_sql(max_hops=3)
    assert "WITH RECURSIVE kg_walk" in cte_sql
    assert "w.depth < 3" in cte_sql
    assert "acl_principals && CAST(:acl_principals AS text[])" in cte_sql

    # Adversarial Black-Hole Hub Vector attack (chunk 'hub-evil' appears in 9/10 unrelated queries)
    batches = [["hub-evil", f"doc-{i}"] for i in range(9)] + [["doc-9"]]
    hub_report = detect_adversarial_hub_vectors(batches, hub_ratio_threshold=0.50, min_queries=10)
    assert hub_report["hub_attack_detected"] is True
    assert hub_report["suspicious_hubs"][0]["chunk_id"] == "hub-evil"

    # Tenant Canary Leak Detection
    reg = TenantCanaryRegistry()
    canary_a = reg.plant_canary("tenant-alpha")
    assert reg.scan_response_for_cross_tenant_leak(active_tenant_id="tenant-alpha", retrieved_texts=[canary_a]) == []
    assert reg.scan_response_for_cross_tenant_leak(active_tenant_id="tenant-beta", retrieved_texts=[canary_a]) == [
        "tenant-alpha"
    ]


def test_bu_embedding_benchmark_harness_and_qwen3_english_instruction():
    from scripts.benchmark_retrieval_and_embeddings import (
        format_qwen3_english_instruction,
        run_bu_retrieval_baseline,
    )

    formatted = format_qwen3_english_instruction("Quy định nghỉ phép năm?")
    assert formatted.startswith("Instruct: Given an enterprise knowledge query")
    assert "Query: Quy định nghỉ phép năm?" in formatted

    res = run_bu_retrieval_baseline(top_k=5)
    assert res["evaluated_cases"] == 24
    assert len(res["embedding_routes"]) == 4
    assert res["hybrid_rrf_plus_reranker"]["recall_at_5"] >= 0.90
