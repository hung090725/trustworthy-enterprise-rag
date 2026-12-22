"""Tests for LLMOps & FinOps: Knowledge Gap Loop, Intelligent LLM Router, Adaptive Budget Caps, Shadow A/B."""

from fastapi.testclient import TestClient
import pytest

from app.ai.cost_accounting import AdaptiveFinOpsGuard
from app.ai.llm_router import classify_query_complexity, route_llm_tier
from app.core.exceptions import AuthorizationError
from app.evaluation.knowledge_gaps import KnowledgeGapQueue
from app.evaluation.shadow_ab import ShadowExperimentManager
from main import app


def test_intelligent_llm_router_complexity_and_finops_auto_downgrade(monkeypatch):
    from app.ai import llm_router as router_mod

    guard = AdaptiveFinOpsGuard(soft_cap_ratio=0.80, default_cap_usd=10.0)
    monkeypatch.setattr(router_mod, "finops_budget_guard", guard)

    assert classify_query_complexity("Nghỉ phép mấy ngày?", source_doc_count=1) == "simple_lookup"
    assert classify_query_complexity("Hãy so sánh rủi ro hợp đồng 2026 và 2027", source_doc_count=3) == "deep_reasoning"

    d_simple = route_llm_tier(question="Nghỉ phép mấy ngày?", tenant_id="t-finops", source_doc_count=1)
    assert d_simple.selected_tier == "economy"
    assert d_simple.downgraded_by_finops is False

    d_deep = route_llm_tier(question="So sánh chính sách thưởng và KPI giữa hai phòng ban", tenant_id="t-finops", source_doc_count=3)
    assert d_deep.selected_tier == "reasoning"

    # Spend 85% (> 80% soft cap) -> auto-downgrade deep_reasoning to economy tier without crashing
    guard.record_spend("t-finops", 8.5)
    d_soft = route_llm_tier(question="So sánh chính sách thưởng và KPI giữa hai phòng ban", tenant_id="t-finops", source_doc_count=3)
    assert d_soft.selected_tier == "economy"
    assert d_soft.downgraded_by_finops is True

    # Spend 100% -> hard cap blocks
    guard.record_spend("t-finops", 2.0)
    with pytest.raises(AuthorizationError):
        route_llm_tier(question="Nghỉ phép mấy ngày?", tenant_id="t-finops", source_doc_count=1)


def test_knowledge_gap_loop_clusters_and_promotes_to_golden_eval():
    q = KnowledgeGapQueue()
    g1 = q.record_gap(tenant_id="t-kg", question="Chính sách trợ cấp thai sản là gì?")
    q.record_gap(tenant_id="t-kg", question="Chính sách trợ cấp thai sản cho nam?")
    summary = q.list_and_cluster("t-kg")
    assert summary["total_gaps"] == 2
    assert summary["pending_review_count"] == 2
    assert len(summary["topic_clusters"]) >= 1

    promoted = q.promote_to_golden_case(
        tenant_id="t-kg",
        gap_id=g1.gap_id,
        expected_answer="Theo luật BHXH hiện hành.",
        expected_document="hr_benefits.txt",
    )
    assert promoted.status == "promoted_to_eval"
    assert promoted.promoted_case["category"] == "knowledge_gap_promoted"


def test_shadow_deployment_traffic_split_and_comparison_report():
    mgr = ShadowExperimentManager()
    mgr.configure(experiment_id="exp-chunk-semantic", tenant_id="t1", candidate_name="semantic-chunking", traffic_percent=10.0)
    sampled = sum(1 for i in range(1000) if mgr.should_sample(f"req-{i}", 10.0))
    assert 60 <= sampled <= 140

    mgr.record_observation(
        experiment_id="exp-chunk-semantic",
        baseline_score=0.80,
        candidate_score=0.92,
        baseline_latency_ms=180.0,
        candidate_latency_ms=195.0,
    )
    rep = mgr.report("exp-chunk-semantic")
    assert rep["quality_delta"] == 0.12
    assert rep["recommendation"] == "promote"


def test_llmops_finops_admin_api_endpoints():
    client = TestClient(app)

    b_res = client.post(
        "/api/v1/admin/llmops/finops/budget",
        headers={"X-Demo-Role": "admin"},
        json={"monthly_cap_usd": 100.0, "department": "sales"},
    )
    assert b_res.status_code == 200
    assert b_res.json()["monthly_cap_usd"] == 100.0

    s_res = client.post(
        "/api/v1/admin/llmops/shadow-ab",
        headers={"X-Demo-Role": "admin"},
        json={"experiment_id": "exp-bge-rerank", "candidate_name": "bge-reranker-v2-m3", "traffic_percent": 10.0},
    )
    assert s_res.status_code == 200
    assert s_res.json()["traffic_percent"] == 10.0

    g_res = client.get("/api/v1/admin/llmops/knowledge-gaps", headers={"X-Demo-Role": "admin"})
    assert g_res.status_code == 200
    assert "topic_clusters" in g_res.json()
