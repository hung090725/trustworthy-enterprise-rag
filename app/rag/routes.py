"""FastAPI router for Evidence-first citation verification."""

from fastapi import APIRouter

from app.rag.evidence_first import (
    ClaimDraft,
    _compose_result,
    verify_claims_against_evidence,
)
from app.rag.schemas import (
    VerifiedCitationSchema,
    VerifyClaimsRequest,
    VerifyClaimsResponse,
)
from app.retrieval.hybrid import EvidenceCandidate

router = APIRouter(prefix="/api/v1/rag", tags=["RAG Verification"])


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
    return VerifyClaimsResponse(
        question=result.question,
        status=result.status,
        answer=result.answer,
        verification_ratio=result.verification_ratio,
        verified_claims=[VerifiedCitationSchema(**vars(item)) for item in result.verified_claims],
        rejected_claims=[VerifiedCitationSchema(**vars(item)) for item in result.rejected_claims],
    )
