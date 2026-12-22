"""Tests for 3-Phase Evidence-First NLI Verifier, Calibrated Abstention, and Temporal RAG Lifecycle + Version Diff."""

from __future__ import annotations

from datetime import date
import json

import httpx

from app.rag.evidence_first import (
    HttpNliVerifierClient,
    answer_with_evidence_verification,
)
from app.rag.temporal import (
    build_temporal_system_directive,
    evaluate_temporal_lifecycle,
    generate_policy_version_diff,
)
from app.retrieval.hybrid import EvidenceCandidate


def test_evidence_first_nli_verifier_rejects_non_entailed_claim_and_triggers_calibrated_abstention():
    cand = EvidenceCandidate(
        evidence_id="e-law-1",
        tenant_id="t-fpt",
        document_id="d-law-1",
        source_file="nghi_dinh_70_2025.txt",
        chunk_index=0,
        content="Từ ngày 01/01/2026, hộ kinh doanh chuyển sang tự kê khai doanh thu thực tế.",
        start_position=0,
        end_position=75,
    )

    class _StubLLM:
        def __init__(self):
            self.last_system = ""

        def generate(self, prompt, *, system=None, **_kw):
            self.last_system = system or ""
            return json.dumps(
                {
                    "claims": [
                        {
                            "statement": "Từ ngày 01/01/2026, hộ kinh doanh được miễn hoàn toàn thuế.",
                            "evidence_id": "e-law-1",
                            "quote": "Từ ngày 01/01/2026, hộ kinh doanh chuyển sang tự kê khai doanh thu thực tế.",
                        }
                    ]
                },
                ensure_ascii=False,
            )

    def _nli_handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"entailment_score": 0.12, "explanation": "contradicts_self_declaration_requirement"},
        )

    nli = HttpNliVerifierClient(
        endpoint_url="http://127.0.0.1:8090/nli",
        model_name="vectara/HHEM-2.1-Open",
        threshold=0.55,
        http_client=httpx.Client(transport=httpx.MockTransport(_nli_handler)),
    )
    llm = _StubLLM()
    res = answer_with_evidence_verification(
        question="Quy định hộ kinh doanh từ 01/01/2026 là gì?",
        evidence=[cand],
        llm=llm,
        domain="legal",
        nli_verifier=nli,
        as_of_date=date(2026, 7, 1),
    )
    assert "as_of_date=2026-07-01" in llm.last_system
    assert res.status == "insufficient_evidence"
    assert len(res.verified_claims) == 0
    assert any("nli_not_entailed" in r.reason for r in res.rejected_claims)


def test_calibrated_abstention_rejects_low_context_precision_and_below_domain_threshold():
    cand = EvidenceCandidate(
        evidence_id="e1",
        tenant_id="t1",
        document_id="d1",
        source_file="policy.txt",
        chunk_index=0,
        content="Nhân viên chính thức được hưởng 12 ngày phép có lương mỗi năm.",
        start_position=0,
        end_position=61,
    )

    class _PartialLLM:
        def generate(self, *_a, **_kw):
            return json.dumps(
                {
                    "claims": [
                        {
                            "statement": "Nhân viên chính thức được hưởng 12 ngày phép có lương mỗi năm.",
                            "evidence_id": "e1",
                            "quote": "Nhân viên chính thức được hưởng 12 ngày phép có lương mỗi năm.",
                        },
                        {
                            "statement": "Nhân viên được tặng xe hơi công ty.",
                            "evidence_id": "missing-id",
                            "quote": "tặng xe hơi",
                        },
                    ]
                },
                ensure_ascii=False,
            )

    # 1/2 = 0.50 < 0.85 threshold for 'legal' domain -> MUST abstain proactively!
    res_legal = answer_with_evidence_verification(
        question="Phép năm?",
        evidence=[cand],
        llm=_PartialLLM(),
        domain="legal",
    )
    assert res_legal.status == "insufficient_evidence"
    assert "0.85" in res_legal.answer

    # Low Context Precision (< 0.50) -> MUST abstain proactively even in general domain!
    res_low_cp = answer_with_evidence_verification(
        question="Phép năm?",
        evidence=[cand],
        llm=_PartialLLM(),
        domain="general",
        context_precision=0.35,
    )
    assert res_low_cp.status == "insufficient_evidence"
    assert "Context Precision" in res_low_cp.answer


def test_temporal_lifecycle_versioned_policy_vs_time_bounded_event_and_version_diff():
    # TIME_BOUNDED_EVENT gets x1.2 boost inside window, 0.0 outside
    ev_active = evaluate_temporal_lifecycle(
        lifecycle_type="TIME_BOUNDED_EVENT",
        valid_from=date(2026, 1, 1),
        valid_to=date(2026, 12, 31),
        as_of_date=date(2026, 6, 15),
    )
    assert ev_active.is_eligible is True and ev_active.score_multiplier == 1.2

    ev_expired = evaluate_temporal_lifecycle(
        lifecycle_type="TIME_BOUNDED_EVENT",
        valid_from=date(2025, 1, 1),
        valid_to=date(2025, 12, 31),
        as_of_date=date(2026, 6, 15),
    )
    assert ev_expired.is_eligible is False and ev_expired.score_multiplier == 0.0

    # VERSIONED_POLICY superseded by newer doc is excluded
    sup = evaluate_temporal_lifecycle(
        lifecycle_type="VERSIONED_POLICY",
        valid_from=date(2025, 1, 1),
        superseded_by_doc_id="policy-2026-v2",
        as_of_date=date(2026, 6, 15),
    )
    assert sup.status == "superseded" and sup.is_eligible is False

    directive = build_temporal_system_directive(date(2026, 7, 1))
    assert "as_of_date=2026-07-01" in directive

    diff = generate_policy_version_diff(
        old_title="Quy định phép năm v1 (2025)",
        old_text="Nhân sự được hưởng 12 ngày phép.\nNghỉ ốm báo trước 09:00.",
        new_title="Quy định phép năm v2 (2026)",
        new_text="Nhân sự được hưởng 14 ngày phép.\nNghỉ ốm báo trước 09:00.",
    )
    assert diff["total_changes"] == 1
    assert "| `replace` |" in diff["markdown_table"]
