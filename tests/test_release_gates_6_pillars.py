"""Tests locking all 6 Quantitative Production Release Acceptance Gates & FinOps TCO-ROI."""

from __future__ import annotations

from scripts.verify_release_gates_6_pillars import evaluate_all_6_release_pillars


def test_all_6_production_release_acceptance_gates_pass():
    res = evaluate_all_6_release_pillars()
    assert res["all_passed"] is True
    assert res["pillar_1_retrieval"]["passed"] is True
    assert res["pillar_2_groundedness"]["passed"] is True
    assert res["pillar_3_security"]["passed"] is True
    assert res["pillar_4_performance"]["passed"] is True
    assert res["pillar_5_finops"]["passed"] is True
    assert res["pillar_5_finops"]["cost_per_1000_queries_usd"] <= 1.40
    assert res["pillar_6_reliability"]["passed"] is True


def test_cfo_full_loaded_tco_roi_and_sensitivity_tiers():
    from app.ai.cost_accounting import calculate_enterprise_tco_roi

    # Base scenario (4h/sprint = 5% productivity) across 50, 200, 500 engineers
    r50 = calculate_enterprise_tco_roi(seats=50, infra_monthly_usd=150.0, sre_fte=0.15, hours_saved_per_sprint=4.0)
    r200 = calculate_enterprise_tco_roi(seats=200, infra_monthly_usd=450.0, sre_fte=0.35, hours_saved_per_sprint=4.0)
    r500 = calculate_enterprise_tco_roi(seats=500, infra_monthly_usd=950.0, sre_fte=0.75, hours_saved_per_sprint=4.0)

    assert r50["tco_savings_vs_20_pct"] >= 50.0 and r50["net_benefit_year1_billion_vnd"] >= 0.80
    assert r200["tco_savings_vs_20_pct"] >= 65.0 and r200["net_benefit_year1_billion_vnd"] >= 4.20
    assert r500["tco_savings_vs_20_pct"] >= 70.0 and r500["net_benefit_year1_billion_vnd"] >= 11.0
    assert r500["productivity_value_billion_vnd"] >= 12.0  # Exceeds 10B VND top iKhien tier

    # Most conservative sensitivity scenario (2h/sprint = 2.5% productivity) must still yield positive ROI across all tiers
    c50 = calculate_enterprise_tco_roi(seats=50, infra_monthly_usd=150.0, sre_fte=0.15, hours_saved_per_sprint=2.0)
    c500 = calculate_enterprise_tco_roi(seats=500, infra_monthly_usd=950.0, sre_fte=0.75, hours_saved_per_sprint=2.0)
    assert c50["net_benefit_year1_billion_vnd"] >= 0.20 and c50["roi_year1_pct"] >= 45.0
    assert c500["net_benefit_year1_billion_vnd"] >= 5.00 and c500["roi_year1_pct"] >= 440.0
