"""End-to-end verification tests for all 4 FPT Software ODC/BU Live Defense Demo Scenarios."""

from __future__ import annotations

from scripts.run_4_fpt_demos import run_all_4_demos


def test_all_4_fpt_odc_bu_live_demo_scenarios():
    res = run_all_4_demos()

    # Demo 1: Japan ODC Hoganshi + Shosetsu v1/v2 + My Number Mod-11 + Tokyo endpoint
    d1 = res["demo_1_japan_odc"]
    assert d1["parser_tier"] == 3 and d1["parser_engine"] == "exstruct_vlm"
    assert d1["merged_cell_forward_filled"] is True
    assert d1["v1_status"] == "superseded" and d1["v2_status"] == "active"
    assert d1["version_diff_changes"] >= 1
    assert d1["my_number_redacted"] is True
    assert "fptcloud.com" in d1["tokyo_endpoint"]

    # Demo 2: Bank A vs Bank B Zero-Trust + Hidden Injection + MCP Rug Pull + ISO 42001/DPIA
    d2 = res["demo_2_zero_trust_redteam"]
    assert d2["cross_tenant_leaks"] == 0
    assert d2["cache_cross_tenant_blocked"] is True
    assert "hidden_styled_prompt_injection" in d2["hidden_injection_signals"]
    assert d2["mcp_rug_pull_blocked"] is True
    assert d2["siem_alerts_count"] == 1
    assert d2["iso42001_controls"] == 38
    assert d2["dpia_form10_ready"] is True

    # Demo 3: 4-Layer Text-to-SQL + GraphRAG + LangGraph HITL + Teams Adaptive Card
    d3 = res["demo_3_ams_hitl_teams"]
    assert "LIMIT 1000" in d3["validated_sql"]
    assert d3["explain_approved"] is True
    assert len(d3["graph_paths"]) >= 1
    assert d3["hitl_paused_status"] == "interrupted_awaiting_review"
    assert d3["teams_card_actions"] == ["approve", "edit", "reject"]
    assert d3["hitl_executed_result"]["jira_key"] == "ALPHA-901"

    # Demo 4: Air-Gapped Local Ollama + 100-Query FPT Token Factory FinOps
    d4 = res["demo_4_airgap_finops"]
    assert d4["airgap_tier"] == 1
    assert d4["airgap_external_blocked"] is True
    assert d4["queries_simulated"] == 100
    assert d4["projected_cost_per_1000_queries_usd"] < 0.50
