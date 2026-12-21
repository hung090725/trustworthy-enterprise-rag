"""Phase 4 Advanced RAG Engineering tests: Context Engineering, Reranker Fallback & Failure Cases."""

from dataclasses import dataclass

import pytest

from app.ai.ollama_client import AIProviderError, LLMProvider
from app.core.exceptions import LLMUnavailableError
from app.core.security import AuthenticatedUser
from app.rag.evidence_first import (
    answer_with_evidence_verification,
    deduplicate_evidence_candidates,
    select_evidence_within_budget,
)
from app.rag.service import ask_question
from app.retrieval.hybrid import EvidenceCandidate


@dataclass
class _StubLLM(LLMProvider):
    response_text: str

    def generate(self, prompt: str, *, system: str = "", temperature: float = 0.1, json_mode: bool = False) -> str:
        return self.response_text


def _cand(eid: str, src: str, idx: int, content: str) -> EvidenceCandidate:
    return EvidenceCandidate(
        evidence_id=eid,
        tenant_id="tenant-abc-demo",
        document_id=f"doc-{src}",
        source_file=src,
        chunk_index=idx,
        content=content,
        start_position=0,
        end_position=len(content),
    )


def test_deduplicate_evidence_and_never_silently_truncate() -> None:
    c1 = _cand("e1", "hr.txt", 0, "Nhân viên chính thức được nghỉ 12 ngày phép năm có hưởng lương.")
    c1_dup = _cand("e2", "hr.txt", 1, "Nhân viên   chính thức được nghỉ 12 ngày phép năm có hưởng lương.")
    c2 = _cand("e3", "it.txt", 0, "Chính sách bảo mật mật khẩu tối thiểu 12 ký tự và bật MFA bắt buộc cho mọi nhân viên.")

    deduped = deduplicate_evidence_candidates([c1, c1_dup, c2])
    assert len(deduped) == 2

    selected, omitted = select_evidence_within_budget([c1, c1_dup, c2], max_context_tokens=35)
    assert len(selected) == 1
    assert omitted == 1

    llm = _StubLLM('{"claims": [{"statement": "Nhân viên nghỉ 12 ngày phép.", "evidence_id": "e1", "quote": "12 ngày phép năm"}]}')
    result = answer_with_evidence_verification(
        question="Nghỉ phép năm?",
        evidence=[c1, c1_dup, c2],
        llm=llm,
        max_context_tokens=35,
    )
    assert result.omitted_evidence_count == 1
    assert "Đã lược bớt 1 đoạn bằng chứng" in result.answer


def test_reranker_failure_falls_back_to_hybrid_rrf(monkeypatch: pytest.MonkeyPatch) -> None:
    from app.rag import service as rag_service

    def broken_rerank(self, query, candidates, *, top_k=None):
        raise RuntimeError("reranker failed")

    monkeypatch.setattr(rag_service.LexicalPhraseReranker, "rerank", broken_rerank)
    corpus = (_cand("e1", "hr.txt", 0, "Nhân viên chính thức được nghỉ 12 ngày phép năm."),)
    user = AuthenticatedUser(user_id="u1", tenant_id="tenant-abc-demo", role="viewer", department="sales")
    llm = _StubLLM('{"claims": [{"statement": "Nghỉ 12 ngày phép.", "evidence_id": "e1", "quote": "12 ngày phép năm"}]}')

    result, hits, _ = ask_question(
        question="nghỉ phép năm",
        top_k=1,
        user=user,
        corpus=corpus,
        llm=llm,
    )
    assert result.status == "verified"
    assert len(hits) == 1


def test_rag_failure_cases_empty_unicode_conflict_injection_and_provider_error() -> None:
    user = AuthenticatedUser(user_id="u1", tenant_id="tenant-abc-demo", role="viewer", department="sales")
    # 1. Empty retrieval -> clean abstention
    empty_res, hits, _ = ask_question(
        question="Câu hỏi không liên quan dữ liệu nào hết xyz123",
        top_k=3,
        user=user,
        corpus=(_cand("e1", "hr.txt", 0, "Quy định nghỉ phép năm."),),
        llm=_StubLLM('{"claims": []}'),
    )
    assert hits == []
    assert empty_res.status == "insufficient_evidence"

    # 2. NFD Unicode Vietnamese diacritics + fabricated citation rejected
    nfd_content = "Nhân viên được nghỉ 12 ngày phép năm."
    nfd_c = _cand("e1", "hr.txt", 0, nfd_content)
    bad_cit_res = answer_with_evidence_verification(
        question="Nghỉ phép?",
        evidence=[nfd_c],
        llm=_StubLLM('{"claims": [{"statement": "Được nghỉ 30 ngày.", "evidence_id": "fake-id", "quote": "30 ngày"}]}'),
    )
    assert bad_cit_res.status == "insufficient_evidence"
    assert len(bad_cit_res.rejected_claims) == 1

    # 3. Conflicting documents detected
    c_a = _cand("e1", "policy_2025.txt", 0, "Nhân viên được nghỉ 12 ngày phép năm.")
    c_b = _cand("e2", "policy_2026.txt", 0, "Nhân viên được nghỉ 15 ngày phép năm.")
    conflict_res = answer_with_evidence_verification(
        question="Nghỉ phép?",
        evidence=[c_a, c_b],
        llm=_StubLLM(
            '{"claims": ['
            '{"statement": "Theo bản cũ được nghỉ 12 ngày phép.", "evidence_id": "e1", "quote": "12 ngày phép"},'
            '{"statement": "Theo bản mới được nghỉ 15 ngày phép.", "evidence_id": "e2", "quote": "15 ngày phép"}'
            ']}'
        ),
    )
    assert conflict_res.has_contradiction is True
    assert conflict_res.source_count == 2

    # 4. Provider failure -> LLMUnavailableError
    class FailingLLM(LLMProvider):
        def generate(self, prompt: str, *, system: str = "", temperature: float = 0.1, json_mode: bool = False) -> str:
            raise AIProviderError("upstream down")

    with pytest.raises(LLMUnavailableError):
        ask_question(
            question="nghỉ phép",
            top_k=1,
            user=user,
            corpus=(nfd_c,),
            llm=FailingLLM(),
        )
