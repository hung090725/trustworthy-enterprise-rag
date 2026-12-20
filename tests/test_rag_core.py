"""Unit and API tests for Lượt 3 Core AI Engineering (Ollama, Hybrid RRF, Evidence-first RAG)."""

import json

from fastapi.testclient import TestClient
import httpx
import pytest

from app.ai.ollama_client import OllamaClient, OllamaClientError
from app.core.security import AuthenticatedUser
from app.rag.evidence_first import (
    answer_with_evidence_verification,
    parse_claim_drafts,
)
from app.retrieval.hybrid import (
    EvidenceCandidate,
    build_pgvector_hybrid_sql,
    cosine_similarity,
    fuse_rankings_rrf,
    retrieve_authorized_hybrid,
)
from main import create_app


class _FakeLLM:
    def __init__(self, raw_response: str) -> None:
        self.raw_response = raw_response
        self.last_prompt: str = ""
        self.last_json_mode: bool = False

    def generate(
        self,
        prompt: str,
        *,
        system: str | None = None,
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> str:
        self.last_prompt = prompt
        self.last_json_mode = json_mode
        return self.raw_response


def test_ollama_client_embed_and_generate_via_mock_transport() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/embed":
            return httpx.Response(200, json={"embeddings": [[0.1, 0.2, 0.3], [0.4, 0.5, 0.6]]})
        if request.url.path == "/api/generate":
            body = json.loads(request.content.decode("utf-8"))
            assert body["format"] == "json"
            assert body["stream"] is False
            return httpx.Response(200, json={"response": '{"claims": []}'})
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as http_client:
        client = OllamaClient(
            base_url="http://localhost:11434",
            expected_dimension=3,
            http_client=http_client,
        )
        vectors = client.embed(["chính sách", "bảo mật"])
        assert len(vectors) == 2
        assert vectors[0] == [0.1, 0.2, 0.3]

        raw = client.generate("Test prompt", json_mode=True)
        assert raw == '{"claims": []}'


def test_ollama_client_rejects_dimension_mismatch() -> None:
    transport = httpx.MockTransport(
        lambda _req: httpx.Response(200, json={"embeddings": [[0.1, 0.2]]})
    )
    with httpx.Client(transport=transport) as http_client:
        client = OllamaClient(expected_dimension=3, http_client=http_client)
        with pytest.raises(OllamaClientError, match="dimension mismatch"):
            client.embed(["hello"])


def test_hybrid_retrieval_enforces_tenant_and_rbac_before_ranking() -> None:
    viewer_hr = AuthenticatedUser(user_id="u1", tenant_id="tenant-a", role="viewer", department="hr")
    candidates = [
        EvidenceCandidate(
            evidence_id="other-tenant",
            tenant_id="tenant-b",
            document_id="doc-b",
            source_file="secret_b.txt",
            chunk_index=0,
            content="Chính sách nghỉ phép mật của tenant khác.",
            start_position=0,
            end_position=41,
            classification="public",
            embedding=(1.0, 0.0, 0.0),
        ),
        EvidenceCandidate(
            evidence_id="restricted-no-grant",
            tenant_id="tenant-a",
            document_id="doc-r",
            source_file="payroll.txt",
            chunk_index=0,
            content="Chính sách nghỉ phép và bảng lương restricted.",
            start_position=0,
            end_position=45,
            classification="restricted",
            embedding=(0.99, 0.01, 0.0),
        ),
        EvidenceCandidate(
            evidence_id="allowed-hr",
            tenant_id="tenant-a",
            document_id="doc-hr",
            source_file="02_chinh_sach_nghi_phep.txt",
            chunk_index=0,
            content="Nhân viên ABC Corporation được nghỉ phép năm 12 ngày.",
            start_position=10,
            end_position=63,
            classification="confidential",
            department="hr",
            grants=(("department", "hr", "read"),),
            embedding=(0.9, 0.1, 0.0),
        ),
    ]

    results = retrieve_authorized_hybrid(
        user=viewer_hr,
        query="nghỉ phép năm",
        candidates=candidates,
        query_embedding=(1.0, 0.0, 0.0),
        top_k=5,
    )

    assert len(results) == 1
    assert results[0].candidate.evidence_id == "allowed-hr"
    assert results[0].vector_score > 0.9
    assert results[0].lexical_score > 0.5


def test_cosine_rrf_and_pgvector_sql_contract() -> None:
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
    assert cosine_similarity([0.0, 0.0], [1.0, 0.0]) == 0.0
    with pytest.raises(ValueError):
        cosine_similarity([1.0], [1.0, 2.0])

    fused = fuse_rankings_rrf(["a", "b"], ["b", "c"], rrf_k=60)
    assert fused["b"] > fused["a"] > fused["c"]

    sql = build_pgvector_hybrid_sql()
    assert "<=>" in sql
    assert "similarity(" in sql
    assert ":tenant_id" in sql
    assert ":allowed_document_ids" in sql


def test_evidence_first_abstains_when_no_evidence_provided() -> None:
    llm = _FakeLLM('{"claims": [{"statement": "Bịa đặt", "evidence_id": "x", "quote": "y"}]}')
    result = answer_with_evidence_verification(
        question="Lương giám đốc bao nhiêu?",
        evidence=[],
        llm=llm,
    )

    assert result.status == "insufficient_evidence"
    assert result.verification_ratio == 0.0
    assert result.verified_claims == ()
    assert llm.last_prompt == ""


def test_evidence_first_verifies_real_quotes_and_rejects_hallucinations() -> None:
    evidence = [
        EvidenceCandidate(
            evidence_id="ev_0",
            tenant_id="tenant-a",
            document_id="doc-02",
            source_file="02_chinh_sach_nghi_phep.txt",
            chunk_index=1,
            content="Nhân viên chính thức được nghỉ phép năm 12 ngày có hưởng lương.",
            start_position=100,
            end_position=161,
        )
    ]
    llm_json = json.dumps(
        {
            "claims": [
                {
                    "statement": "Nhân viên chính thức được nghỉ phép năm 12 ngày có hưởng lương.",
                    "evidence_id": "ev_0",
                    "quote": "nghỉ phép năm 12 ngày có hưởng lương",
                },
                {
                    "statement": "Nhân viên được nghỉ thêm 30 ngày không cần duyệt.",
                    "evidence_id": "ev_0",
                    "quote": "nghỉ thêm 30 ngày không cần duyệt",
                },
                {
                    "statement": "Thông tin lấy từ tài liệu không tồn tại.",
                    "evidence_id": "ev_999",
                    "quote": "abc",
                },
            ]
        },
        ensure_ascii=False,
    )
    llm = _FakeLLM(llm_json)

    result = answer_with_evidence_verification(
        question="Nhân viên được nghỉ phép năm bao nhiêu ngày?",
        evidence=evidence,
        llm=llm,
    )

    assert llm.last_json_mode is True
    assert result.status == "partially_verified"
    assert result.verification_ratio == pytest.approx(round(1 / 3, 4))
    assert len(result.verified_claims) == 1
    assert len(result.rejected_claims) == 2

    vc = result.verified_claims[0]
    assert vc.source_file == "02_chinh_sach_nghi_phep.txt"
    assert vc.chunk_index == 1
    assert vc.start_position == 100 + evidence[0].content.index(vc.quote)
    assert vc.end_position == vc.start_position + len(vc.quote)
    assert "[02_chinh_sach_nghi_phep.txt#chunk-1]" in result.answer
    assert "30 ngày" not in result.answer


def test_parse_claim_drafts_handles_fenced_json() -> None:
    drafts = parse_claim_drafts('```json\n{"claims": [{"statement": "A", "evidence_id": "e1", "quote": "q"}]}\n```')
    assert len(drafts) == 1
    assert drafts[0].evidence_id == "e1"


def test_rag_verify_claims_api_endpoint() -> None:
    client = TestClient(create_app())
    response = client.post(
        "/api/v1/rag/verify-claims",
        json={
            "question": "ABC Corporation quy định bảo mật ra sao?",
            "evidence": [
                {
                    "evidence_id": "ev_1",
                    "source_file": "05_huong_dan_su_dung_he_thong.txt",
                    "chunk_index": 0,
                    "content": "Không chia sẻ mật khẩu hoặc mã xác thực cho người khác.",
                    "start_position": 20,
                    "end_position": 75,
                }
            ],
            "claims": [
                {
                    "statement": "Không được chia sẻ mật khẩu hoặc mã xác thực.",
                    "evidence_id": "ev_1",
                    "quote": "Không chia sẻ mật khẩu hoặc mã xác thực",
                },
                {
                    "statement": "Có thể chia sẻ mật khẩu cho đồng nghiệp.",
                    "evidence_id": "ev_1",
                    "quote": "chia sẻ mật khẩu cho đồng nghiệp",
                },
            ],
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "partially_verified"
    assert body["verification_ratio"] == 0.5
    assert len(body["verified_claims"]) == 1
    assert body["verified_claims"][0]["start_position"] == 20
    assert len(body["rejected_claims"]) == 1
    assert body["rejected_claims"][0]["reason"] == "quote_not_found_in_source_chunk"
