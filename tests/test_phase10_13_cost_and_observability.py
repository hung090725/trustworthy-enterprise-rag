"""Phase 11 & 13 tests: Token & Cost Accounting and MetricsCollector tracking."""

from app.ai.cost_accounting import estimate_llm_operation_cost, resolve_llm_pricing
from app.core.metrics import MetricsCollector


def test_llm_cost_accounting_distinguishes_free_tier_shadow_cost_and_local_infra() -> None:
    gemini_rule = resolve_llm_pricing(model_name="gemini-3.5-flash-lite")
    assert gemini_rule.billing_mode == "free_tier_quota"
    assert gemini_rule.input_cost_per_1m_tokens_usd > 0.0

    gemini_est = estimate_llm_operation_cost(
        model_name="gemini-3.5-flash-lite",
        input_tokens=2000,
        output_tokens=500,
    )
    assert gemini_est.actual_billed_usd == 0.0
    assert gemini_est.estimated_total_cost_usd > 0.0

    ollama_est = estimate_llm_operation_cost(
        model_name="qwen2.5:7b",
        input_tokens=2000,
        output_tokens=500,
    )
    assert ollama_est.billing_mode == "local_inference"
    assert ollama_est.estimated_api_cost_usd == 0.0
    assert ollama_est.estimated_infra_cost_usd > 0.0


def test_metrics_collector_tracks_tokens_and_estimated_cost() -> None:
    m = MetricsCollector()
    m.record_token_cost(
        embedding_tokens=150,
        llm_input_tokens=800,
        llm_output_tokens=200,
        estimated_cost_usd=0.000125,
    )
    snap = m.snapshot()["cost_and_tokens"]
    assert snap["embedding_tokens_total"] == 150
    assert snap["llm_input_tokens_total"] == 800
    assert snap["llm_output_tokens_total"] == 200
    assert snap["estimated_cost_usd_total"] == 0.000125
