"""FastAPI router for Evidence-first question answering and citation verification."""

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Depends

from app.ai.ollama_client import LLMProvider
from app.api.schemas import ErrorResponse
from app.core.config import settings
from app.core.exceptions import DocumentReadError
from app.core.security import AuthenticatedUser
from app.db.session import get_session_factory
from app.evaluation.dashboard import detect_quality_degradation, list_evaluation_runs
from app.evaluation.regression import run_regression_suite
from app.rag.evidence_first import (
    ClaimDraft,
    EvidenceFirstResult,
    _compose_result,
    verify_claims_against_evidence,
)
from app.rag.history import list_chat_history, save_message_feedback, save_rag_interaction
from app.rag.schemas import (
    AskRequest,
    AskResponse,
    DemoProfileSchema,
    FeedbackRequest,
    RetrievedEvidenceSchema,
    VerifiedCitationSchema,
    VerifyClaimsRequest,
    VerifyClaimsResponse,
)
from app.rag.service import (
    DEMO_PROFILES,
    _resolve_tenant_row,
    ask_question,
    get_corpus,
    get_llm,
    resolve_request_user,
)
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
        "has_contradiction": result.has_contradiction,
        "contradiction_note": result.contradiction_note,
        "source_count": result.source_count,
    }


@router.post(
    "/verify-claims",
    response_model=VerifyClaimsResponse,
    summary="Verify atomic claims and citations against supplied evidence blocks",
)
def verify_claims_endpoint(
    payload: VerifyClaimsRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> VerifyClaimsResponse:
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


@router.get(
    "/eval/summary",
    summary="Run deterministic golden evaluation regression summary",
)
def eval_summary_endpoint(
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    """Return quantitative retrieval & abstention metrics on the golden dataset."""
    return run_regression_suite().to_dict()


@router.get(
    "/eval/history",
    summary="List persisted evaluation runs and detect quality degradation",
)
def eval_history_endpoint(
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    """Return evaluation run history and automatic comparison of the two most recent runs."""
    history_dir = Path(__file__).resolve().parent.parent.parent / "data" / "eval" / "history"
    runs = list_evaluation_runs(history_dir)
    degradation = (
        detect_quality_degradation(baseline=runs[1], candidate=runs[0])
        if len(runs) >= 2
        else None
    )
    return {
        "total_runs": len(runs),
        "runs": [asdict(r) for r in runs],
        "latest_comparison": degradation,
    }


@router.get(
    "/demo-profiles",
    response_model=list[DemoProfileSchema],
    summary="List non-sensitive RBAC & tenant profiles for interactive demo",
)
def list_demo_profiles() -> list[DemoProfileSchema]:
    """Return built-in demo RBAC profiles (non-sensitive mock roles only)."""
    return [DemoProfileSchema(**p) for p in DEMO_PROFILES]


@router.post(
    "/ask",
    response_model=AskResponse,
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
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
    result, hits, data_source = ask_question(
        question=payload.question,
        top_k=payload.top_k,
        user=user,
        corpus=corpus,
        llm=llm,
        use_db=payload.use_db,
        tenant_slug=payload.tenant_slug,
        use_cache=True,
    )
    conv_id: str | None = None
    msg_id: str | None = None
    if payload.use_db and settings.database_url:
        try:
            SessionLocal = get_session_factory()
            with SessionLocal() as session:
                tenant = _resolve_tenant_row(session, user, payload.tenant_slug)
                if tenant is not None:
                    db_user = AuthenticatedUser(
                        user_id=user.user_id,
                        tenant_id=str(tenant.id),
                        role=user.role,
                        department=user.department,
                        email=user.email,
                    )
                    conv_id, msg_id = save_rag_interaction(
                        session,
                        user=db_user,
                        question=payload.question,
                        result=result,
                    )
        except Exception:
            pass

    return AskResponse(
        **_result_fields(result),
        data_source=data_source,
        active_tenant=user.tenant_id,
        active_role=user.role,
        active_department=user.department,
        conversation_id=conv_id,
        message_id=msg_id,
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


@router.get("/history", summary="List persisted RAG chat history for current tenant/user")
def rag_history_endpoint(
    user: AuthenticatedUser = Depends(resolve_request_user),
    tenant_slug: str = "abc-corp",
) -> dict[str, object]:
    if not settings.database_url:
        return {"items": []}
    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_tenant_row(session, user, tenant_slug)
        if tenant is None:
            return {"items": []}
        db_user = AuthenticatedUser(
            user_id=user.user_id,
            tenant_id=str(tenant.id),
            role=user.role,
            department=user.department,
            email=user.email,
        )
        return {"items": list_chat_history(session, user=db_user, limit=15)}


@router.post("/feedback", summary="Save user feedback (+1/-1) for a persisted RAG message")
def rag_feedback_endpoint(
    payload: FeedbackRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
    tenant_slug: str = "abc-corp",
) -> dict[str, str]:
    if not settings.database_url:
        return {"status": "recorded_in_session", "feedback_id": ""}
    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_tenant_row(session, user, tenant_slug)
        if tenant is None:
            raise DocumentReadError("Tenant not found.")
        db_user = AuthenticatedUser(
            user_id=user.user_id,
            tenant_id=str(tenant.id),
            role=user.role,
            department=user.department,
            email=user.email,
        )
        try:
            fb_id = save_message_feedback(
                session,
                user=db_user,
                message_id=payload.message_id,
                rating=payload.rating,
                comment=payload.comment,
            )
        except ValueError as exc:
            raise DocumentReadError(str(exc)) from exc
        return {"status": "persisted", "feedback_id": fb_id}
