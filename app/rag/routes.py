"""FastAPI router for Evidence-first question answering and citation verification."""

from fastapi import APIRouter, Depends

from app.ai.ollama_client import LLMProvider
from app.api.schemas import ErrorResponse
from app.core.security import AuthenticatedUser
from app.rag.evidence_first import (
    ClaimDraft,
    EvidenceFirstResult,
    _compose_result,
    verify_claims_against_evidence,
)
from app.rag.schemas import (
    AskRequest,
    AskResponse,
    RetrievedEvidenceSchema,
    VerifiedCitationSchema,
    VerifyClaimsRequest,
    VerifyClaimsResponse,
)
from app.rag.service import ask_question, get_corpus, get_llm, resolve_request_user
from app.retrieval.hybrid import EvidenceCandidate

router = APIRouter(prefix="/api/v1/rag", tags=["RAG Verification"])


def _result_fields(result: EvidenceFirstResult) -> dict[str, object]:
    return {
        "question": result.question,
        "status": result.status,
        "answer": result.answer,
        "verification_ratio": result.verification_ratio,
        "verified_claims": [VerifiedCitationSchema(**vars(item)) for item in result.verified_claims],
        "rejected_claims": [VerifiedCitationSchema(**vars(item)) for item in result.rejected_claims],
    }


@router.post(
    "/verify-claims",
    response_model=VerifyClaimsResponse,
    summary="Verify atomic claims and citations against supplied evidence blocks",
)
def verify_claims_endpoint(payload: VerifyClaimsRequest) -> VerifyClaimsResponse:
    """Independently check whether each claim's cited evidence_id and quote match verbatim."""
    candidates = [
        EvidenceCandidate(
            evidence_id=item.evidence_id,
            tenant_id="inline-verification",
            document_id=item.source_file,
            source_file=item.source_file,
            chunk_index=item.chunk_index,
            content=item.content,
            start_position=item.start_position,
            end_position=item.end_position,
        )
        for item in payload.evidence
    ]
    drafts = [
        ClaimDraft(statement=c.statement, evidence_id=c.evidence_id, quote=c.quote)
        for c in payload.claims
    ]
    verified, rejected = verify_claims_against_evidence(drafts, candidates)
    result = _compose_result(payload.question, verified, rejected)
    return VerifyClaimsResponse(**_result_fields(result))


@router.post(
    "/ask",
    response_model=AskResponse,
    responses={
        401: {"model": ErrorResponse},
        502: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
    summary="Ask a question: authorized retrieval -> LLM claims -> backend citation verification",
)
def ask_endpoint(
    payload: AskRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
    llm: LLMProvider = Depends(get_llm),
) -> AskResponse:
    """Answer only from evidence the caller may read; unverified claims are never returned as answer."""
    result, hits = ask_question(
        question=payload.question,
        top_k=payload.top_k,
        user=user,
        corpus=corpus,
        llm=llm,
    )
    return AskResponse(
        **_result_fields(result),
        retrieved_evidence=[
            RetrievedEvidenceSchema(
                evidence_id=hit.candidate.evidence_id,
                source_file=hit.candidate.source_file,
                chunk_index=hit.candidate.chunk_index,
                start_position=hit.candidate.start_position,
                end_position=hit.candidate.end_position,
                lexical_score=hit.lexical_score,
                vector_score=hit.vector_score,
                rrf_score=hit.rrf_score,
                rank=hit.rank,
            )
            for hit in hits
        ],
    )
