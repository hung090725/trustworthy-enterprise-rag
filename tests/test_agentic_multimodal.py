"""Tests for Agentic & Multimodal RAG: query rewriting, NLI polarity, BGE reranker, table OCR, diff, audit, HITL."""

from dataclasses import replace
import json

from fastapi.testclient import TestClient
import httpx

from app.core.security import AuthenticatedUser
from app.ingestion.ocr import parse_markdown_tables_to_json
from app.rag.evidence_first import ClaimDraft, verify_claims_against_evidence
from app.rag.query_rewriter import ConversationTurn, rewrite_conversational_query
from app.rag.routes import get_llm
from app.retrieval.hybrid import EvidenceCandidate, RetrievedEvidence
from app.retrieval.reranker import CrossEncoderApiReranker
from main import app


def test_conversational_query_rewriter_handles_followups():
    history = [
        ConversationTurn(role="user", content="Chính sách nghỉ phép năm tại ABC Corporation là gì?"),
        ConversationTurn(role="assistant", content="Nhân viên chính thức được 12 ngày phép năm."),
    ]
    rewritten = rewrite_conversational_query("Còn nghỉ ốm thì sao?", history)
    assert "nghỉ ốm" in rewritten.lower()
    assert "nghỉ phép năm" in rewritten.lower()

    standalone = "Quy định bảo mật thông tin khách hàng gồm những yêu cầu bắt buộc nào?"
    assert rewrite_conversational_query(standalone, history) == standalone


def test_nli_polarity_contradiction_rejects_opposite_claim():
    cand = EvidenceCandidate(
        evidence_id="doc1#chunk-0",
        tenant_id="t1",
        document_id="doc1",
        source_file="security.txt",
        chunk_index=0,
        content="Nhân viên không được phép sao chép dữ liệu khách hàng ra USB cá nhân.",
        start_position=0,
        end_position=68,
    )
    bad_claim = ClaimDraft(
        statement="Nhân viên được phép sao chép dữ liệu khách hàng ra USB cá nhân.",
        evidence_id="doc1#chunk-0",
        quote="không được phép sao chép dữ liệu khách hàng ra USB cá nhân",
    )
    verified, rejected = verify_claims_against_evidence([bad_claim], [cand])
    assert len(verified) == 0
    assert len(rejected) == 1
    assert rejected[0].reason == "claim_polarity_contradicts_quote"


def test_cross_encoder_api_reranker_reorders_by_relevance():
    c1 = EvidenceCandidate("e1", "t1", "d1", "a.txt", 0, "Quy định chung về văn phòng.", 0, 28)
    c2 = EvidenceCandidate("e2", "t1", "d2", "b.txt", 0, "Chính sách nghỉ ốm hưởng BHXH 75%.", 0, 32)
    hits = [
        RetrievedEvidence(candidate=c1, vector_score=0.6, lexical_score=0.4, rrf_score=0.02, rank=1),
        RetrievedEvidence(candidate=c2, vector_score=0.55, lexical_score=0.5, rrf_score=0.019, rank=2),
    ]

    def handler(_req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"results": [{"index": 1, "relevance_score": 0.94}, {"index": 0, "relevance_score": 0.12}]})

    reranker = CrossEncoderApiReranker(
        endpoint_url="https://rerank.example/v1/rerank",
        model="BAAI/bge-reranker-v2-m3",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    out = reranker.rerank("nghỉ ốm hưởng bao nhiêu", hits, top_k=2)
    assert [x.candidate.evidence_id for x in out] == ["e2", "e1"]
    assert [x.rank for x in out] == [1, 2]


def test_multimodal_markdown_table_parser_extracts_structured_json():
    md = """
| Hạng mục | Năm 2026 | Năm 2027 |
| :--- | :--- | :--- |
| Phép năm | 12 ngày | 15 ngày |
| Phụ cấp ăn trưa | 730.000 VND | 900.000 VND |
"""
    tables = parse_markdown_tables_to_json(md)
    assert len(tables) == 1
    assert tables[0]["headers"] == ["Hạng mục", "Năm 2026", "Năm 2027"]
    assert tables[0]["rows"][0]["Năm 2027"] == "15 ngày"


def test_agentic_workflows_diff_compliance_audit_and_hitl():
    client = TestClient(app)

    diff_resp = client.post(
        "/api/v1/rag/workflows/diff",
        json={
            "old_label": "Chính sách 2026",
            "new_label": "Chính sách 2027",
            "old_text": "Nhân viên chính thức được hưởng 12 ngày nghỉ phép năm.\nLàm việc từ 08:30 đến 17:30.",
            "new_text": "Nhân viên chính thức được hưởng 15 ngày nghỉ phép năm.\nLàm việc từ 08:30 đến 17:30.",
        },
    )
    assert diff_resp.status_code == 200
    diff_data = diff_resp.json()
    assert diff_data["total_changes"] >= 1
    assert diff_data["numeric_impact_count"] >= 1

    audit_resp = client.post(
        "/api/v1/rag/workflows/compliance-audit",
        json={
            "draft_text": "Nhân viên chính thức tại ABC Corporation được hưởng 30 ngày nghỉ phép năm có nguyên lương.",
            "top_k": 3,
        },
    )
    assert audit_resp.status_code == 200
    audit_data = audit_resp.json()
    assert audit_data["total_clauses_checked"] == 1
    assert audit_data["violation_count"] == 1
    assert audit_data["overall_status"] == "non_compliant"

    draft_resp = client.post(
        "/api/v1/rag/workflows/actions/draft",
        json={
            "action_type": "leave_request",
            "title": "Xin nghỉ phép 2 ngày",
            "payload": {"days": 2, "reason": "Việc gia đình"},
        },
    )
    assert draft_resp.status_code == 200
    action = draft_resp.json()
    assert action["status"] == "pending_approval"

    confirm_resp = client.post(
        f"/api/v1/rag/workflows/actions/{action['action_id']}/confirm",
        json={"decision": "approve", "comment": "Đã kiểm tra số ngày phép"},
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["status"] == "approved_executed"
