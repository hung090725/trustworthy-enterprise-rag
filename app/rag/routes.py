"""FastAPI router for Evidence-first question answering and citation verification."""

from dataclasses import asdict
import json
from pathlib import Path
import queue
import threading

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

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
from app.rag.history import get_conversation_turns, list_chat_history, save_message_feedback, save_rag_interaction
from app.rag.query_rewriter import ConversationTurn
from app.rag.schemas import (
    AskRequest,
    AskResponse,
    ComplianceAuditRequest,
    DemoProfileSchema,
    DocumentDiffRequest,
    FeedbackRequest,
    GovernedSqlRequest,
    GraphQueryRequest,
    HitlConfirmRequest,
    HitlDraftRequest,
    RetrievedEvidenceSchema,
    VerifiedCitationSchema,
    VerifyClaimsRequest,
    VerifyClaimsResponse,
)
from app.rag.text_to_sql import execute_governed_sql, validate_readonly_sql
from app.rag.workflows import compare_document_versions, hitl_action_store, run_compliance_audit
from app.retrieval.graph_rag import knowledge_graph_store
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


def _build_ask_response(
    *,
    payload: AskRequest,
    user: AuthenticatedUser,
    result: EvidenceFirstResult,
    hits,
    data_source: str,
) -> AskResponse:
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
                        conversation_id=payload.conversation_id,
                    )
        except Exception:
            pass

    rewritten_q = result.question if result.question != payload.question.strip() else None
    return AskResponse(
        **_result_fields(result),
        data_source=data_source,
        active_tenant=user.tenant_id,
        active_role=user.role,
        active_department=user.department,
        conversation_id=conv_id or payload.conversation_id,
        message_id=msg_id,
        rewritten_question=rewritten_q,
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


def _resolve_history_turns(payload: AskRequest, user: AuthenticatedUser) -> list[ConversationTurn]:
    turns = [ConversationTurn(role=t.role, content=t.content) for t in payload.history]
    if not turns and payload.conversation_id and payload.use_db and settings.database_url:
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
                    db_turns = get_conversation_turns(
                        session, user=db_user, conversation_id=payload.conversation_id
                    )
                    turns = [ConversationTurn(role=r["role"], content=r["content"]) for r in db_turns]
        except Exception:
            pass
    return turns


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
    turns = _resolve_history_turns(payload, user)
    result, hits, data_source = ask_question(
        question=payload.question,
        top_k=payload.top_k,
        user=user,
        corpus=corpus,
        llm=llm,
        use_db=payload.use_db,
        tenant_slug=payload.tenant_slug,
        use_cache=True,
        conversation_history=turns,
    )
    return _build_ask_response(
        payload=payload,
        user=user,
        result=result,
        hits=hits,
        data_source=data_source,
    )


def _sse_frame(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post(
    "/ask/stream",
    summary="Stream RAG progress stages and verified answer over Server-Sent Events (SSE)",
)
def ask_stream_endpoint(
    payload: AskRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
    llm: LLMProvider = Depends(get_llm),
) -> StreamingResponse:
    """Stream real-time retrieval, generation, citation verification, and final verified result via SSE."""
    events: queue.Queue[str | None] = queue.Queue()

    def _run() -> None:
        try:
            turns = _resolve_history_turns(payload, user)
            result, hits, data_source = ask_question(
                question=payload.question,
                top_k=payload.top_k,
                user=user,
                corpus=corpus,
                llm=llm,
                use_db=payload.use_db,
                tenant_slug=payload.tenant_slug,
                use_cache=True,
                on_stage=lambda stage, message: events.put(
                    _sse_frame("status", {"stage": stage, "message": message})
                ),
                conversation_history=turns,
            )
            events.put(_sse_frame("status", {"stage": "verifying", "message": "Đã hoàn tất kiểm chứng trích dẫn."}))
            resp = _build_ask_response(
                payload=payload,
                user=user,
                result=result,
                hits=hits,
                data_source=data_source,
            )
            events.put(_sse_frame("result", resp.model_dump()))
            events.put(_sse_frame("done", {"ok": True}))
        except Exception as exc:
            events.put(_sse_frame("error", {"error": type(exc).__name__, "message": str(exc)}))
        finally:
            events.put(None)

    threading.Thread(target=_run, daemon=True, name="rag-sse-stream").start()

    def _iter_frames():
        while True:
            frame = events.get()
            if frame is None:
                break
            yield frame

    return StreamingResponse(
        _iter_frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/workflows/diff", summary="Compare two policy/contract versions and analyze numeric/clause impact")
def diff_versions_endpoint(
    payload: DocumentDiffRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return compare_document_versions(
        old_label=payload.old_label,
        new_label=payload.new_label,
        old_text=payload.old_text,
        new_text=payload.new_text,
    )


@router.post("/workflows/compliance-audit", summary="Audit a draft policy against authorized enterprise rules")
def compliance_audit_endpoint(
    payload: ComplianceAuditRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
) -> dict[str, object]:
    return run_compliance_audit(
        draft_text=payload.draft_text,
        user=user,
        candidates=corpus,
        top_k=payload.top_k,
    )


@router.post("/workflows/actions/draft", summary="Create a Human-in-the-Loop draft action (never executed without approval)")
def draft_hitl_action_endpoint(
    payload: HitlDraftRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    rec = hitl_action_store.create_draft(
        user=user,
        action_type=payload.action_type,
        title=payload.title,
        payload=payload.payload,
    )
    return asdict(rec)


@router.post("/workflows/actions/{action_id}/confirm", summary="Approve or reject a pending HITL draft action")
def confirm_hitl_action_endpoint(
    action_id: str,
    payload: HitlConfirmRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    try:
        rec = hitl_action_store.confirm(
            user=user,
            action_id=action_id,
            decision=payload.decision,
            comment=payload.comment,
        )
        return asdict(rec)
    except KeyError as exc:
        raise DocumentReadError(str(exc)) from exc


@router.post("/graph/query", summary="Multi-hop Knowledge Graph impact traversal scoped by tenant")
def graph_query_endpoint(
    payload: GraphQueryRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return knowledge_graph_store.traverse_impact(
        tenant_id=user.tenant_id,
        start_query=payload.query,
        max_hops=payload.max_hops,
    )


@router.post("/sql/query", summary="Execute a governed read-only SELECT query under tenant RLS")
def governed_sql_endpoint(
    payload: GovernedSqlRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    if user.role not in {"admin", "org_admin", "super_admin", "department_manager", "auditor"}:
        from app.core.exceptions import AuthorizationError

        raise AuthorizationError("Only authorized analysts, managers, or admins may execute governed SQL queries.")
    validate_readonly_sql(payload.sql)
    if not settings.database_url:
        return {
            "tenant_id": user.tenant_id,
            "governed_by_rls": False,
            "validated_readonly": True,
            "row_count": 0,
            "columns": [],
            "rows": [],
        }
    SessionLocal = get_session_factory()
    with SessionLocal() as session:
        return execute_governed_sql(
            session,
            tenant_id=user.tenant_id,
            sql=payload.sql,
            max_rows=payload.max_rows,
        )


@router.get("/citations/preview", summary="Return authorized source chunk with exact character offsets for visual highlighting")
def citation_preview_endpoint(
    source_file: str,
    chunk_index: int = 0,
    quote: str = "",
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
) -> dict[str, object]:
    from app.core.security import can_access_document

    for cand in corpus:
        if cand.source_file == source_file and cand.chunk_index == chunk_index:
            if not can_access_document(
                user,
                document_tenant_id=cand.tenant_id,
                document_classification=cand.classification,
                document_department=cand.department,
            ):
                raise DocumentReadError("Access denied for requested citation source.")
            idx = cand.content.find(quote) if quote else -1
            return {
                "source_file": cand.source_file,
                "chunk_index": cand.chunk_index,
                "start_position": cand.start_position,
                "end_position": cand.end_position,
                "content": cand.content,
                "highlight_start": idx if idx >= 0 else None,
                "highlight_end": (idx + len(quote)) if idx >= 0 else None,
            }
    raise DocumentReadError(f"Citation source '{source_file}#chunk-{chunk_index}' not found.")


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
