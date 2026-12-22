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
