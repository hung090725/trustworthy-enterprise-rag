"""End-to-end question answering service: authorized retrieval -> LLM claims -> citation verification."""

from collections.abc import Callable
from functools import lru_cache
import json
import time
import uuid

from fastapi import Header
from sqlalchemy import select

from app.ai.cost_accounting import estimate_llm_operation_cost, finops_budget_guard
from app.evaluation.knowledge_gaps import knowledge_gap_queue
from app.observability.tracing import rag_tracer
from app.ai.embedding_service import estimate_token_count
from app.ai.factory import create_embedding_provider, create_llm_provider
from app.ai.ollama_client import AIProviderError, EmbeddingProvider, LLMProvider
from app.core.audit_chain import tamper_evident_audit_chain
from app.core.config import settings
from app.core.exceptions import AuthorizationError, LLMOutputError, LLMUnavailableError
from app.core.metrics import metrics_collector
from app.core.resilience import CircuitOpenError, embedding_circuit_breaker, llm_circuit_breaker
from app.core.security import VALID_ROLES, AuthenticatedUser, get_optional_user, require_auth
from app.core.tenant_api_keys import tenant_api_key_manager
from app.core.tenant_quota import tenant_quota_manager
from app.db.models import Tenant
from app.db.repository import DocumentRepository
from app.db.session import get_read_session_factory, get_session_factory
from app.evaluation.metrics import build_mock_corpus_candidates
from app.rag.cache import rag_answer_cache
from app.rag.evidence_first import EvidenceFirstResult, answer_with_evidence_verification
from app.rag.query_rewriter import ConversationTurn, rewrite_conversational_query
from app.retrieval.hybrid import EvidenceCandidate, RetrievedEvidence, retrieve_authorized_hybrid
from app.retrieval.reranker import LexicalPhraseReranker, get_configured_reranker

# Demo tenant used when AUTH_ENABLED=false (local learning mode with mock ABC Corporation data only).
DEMO_TENANT_ID = "tenant-abc-demo"
MIN_LEXICAL_SCORE = 0.25

DEMO_PROFILES: tuple[dict[str, str | None], ...] = (
    {
        "id": "sales_viewer",
        "label": "Nhân viên Sales (ABC Corp · viewer · sales)",
        "tenant_slug": "abc-corp",
        "role": "viewer",
        "department": "sales",
        "description": "Chỉ đọc tài liệu public/internal; BỊ CHẶN tài liệu mật phòng HR/Finance.",
    },
    {
        "id": "hr_viewer",
        "label": "Nhân sự HR (ABC Corp · viewer · hr)",
        "tenant_slug": "abc-corp",
        "role": "viewer",
        "department": "hr",
        "description": "Đọc được public/internal và tài liệu confidential thuộc phòng HR.",
    },
    {
        "id": "abc_admin",
        "label": "Quản trị viên (ABC Corp · admin)",
        "tenant_slug": "abc-corp",
        "role": "admin",
        "department": "it",
        "description": "Toàn quyền truy xuất mọi tài liệu bên trong tenant ABC Corp.",
    },
    {
        "id": "other_tenant_admin",
        "label": "Tenant khác / Xâm nhập chéo (other-corp · admin)",
        "tenant_slug": "other-corp",
        "role": "admin",
        "department": None,
        "description": "Dù là admin của tenant khác vẫn bị chặn tuyệt đối (0 tài liệu).",
    },
)


@lru_cache(maxsize=1)
def _load_demo_corpus() -> tuple[EvidenceCandidate, ...]:
    return tuple(build_mock_corpus_candidates(settings.data_dir, tenant_id=DEMO_TENANT_ID))


def get_corpus() -> tuple[EvidenceCandidate, ...]:
    """FastAPI dependency returning the in-memory demo corpus."""
    return _load_demo_corpus()


def get_llm() -> LLMProvider:
    """FastAPI dependency returning the configured LLM provider (Gemini default or Ollama)."""
    return create_llm_provider()


def get_embedder() -> EmbeddingProvider:
    """FastAPI dependency returning the configured Embedding provider (768d)."""
    return create_embedding_provider()


def resolve_request_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
    demo_tenant: str | None = Header(default=None, alias="X-Demo-Tenant"),
    demo_role: str | None = Header(default=None, alias="X-Demo-Role"),
    demo_department: str | None = Header(default=None, alias="X-Demo-Department"),
) -> AuthenticatedUser:
    """Authenticate via X-API-Key (RAG-as-a-Service), JWT Bearer, or non-production demo headers."""
    if x_api_key and x_api_key.strip():
        api_user, _rec = tenant_api_key_manager.authenticate_and_consume(x_api_key)
        return api_user
    if settings.auth_enabled:
        return require_auth(authorization)
    user = get_optional_user(authorization)
    if user is not None:
        return user

    if settings.app_env != "production" and (demo_tenant or demo_role or demo_department):
        role = (demo_role or "viewer").strip().lower()
        if role not in VALID_ROLES:
            raise AuthorizationError(f"Invalid demo role: {role!r}")
        tenant = (demo_tenant or DEMO_TENANT_ID).strip().lower() or DEMO_TENANT_ID
        dept = demo_department.strip().lower() if demo_department and demo_department.strip() else None
        return AuthenticatedUser(
            user_id=f"demo-{role}-{dept or 'general'}",
            tenant_id=tenant,
            role=role,
            department=dept,
        )

    return AuthenticatedUser(
        user_id="anonymous-demo",
        tenant_id=DEMO_TENANT_ID,
        role="viewer",
        department="sales",
    )


def _resolve_tenant_row(session, user: AuthenticatedUser, tenant_slug: str) -> Tenant | None:
    """Resolve Tenant by UUID when user.tenant_id is a real JWT UUID, otherwise by slug."""
    if user.tenant_id not in {DEMO_TENANT_ID, ""}:
        try:
            tid = uuid.UUID(user.tenant_id)
            row = session.execute(select(Tenant).where(Tenant.id == tid)).scalar_one_or_none()
            if row is not None:
                return row
        except ValueError:
            pass
        return session.execute(
            select(Tenant).where(Tenant.slug == user.tenant_id.strip().lower())
        ).scalar_one_or_none()

    target_slug = tenant_slug.strip().lower()
    return session.execute(select(Tenant).where(Tenant.slug == target_slug)).scalar_one_or_none()


def _fetch_db_candidates(
    *,
    user: AuthenticatedUser,
    tenant_slug: str,
) -> tuple[list[EvidenceCandidate], AuthenticatedUser]:
    """Resolve tenant by UUID/slug in PostgreSQL and return strictly RBAC-filtered chunks + DB-scoped user."""
    if not settings.database_url:
        return [], user

    SessionLocal = get_read_session_factory() if settings.database_read_url else get_session_factory()
    with SessionLocal() as session:
        tenant = _resolve_tenant_row(session, user, tenant_slug)
        if tenant is None:
            return [], user
        db_user = AuthenticatedUser(
            user_id=user.user_id,
            tenant_id=str(tenant.id),
            role=user.role,
            department=user.department,
            email=user.email,
        )
        return DocumentRepository(session).fetch_authorized_candidates(db_user), db_user


def _search_db_pgvector_bounded(
    *,
    user: AuthenticatedUser,
    tenant_slug: str,
    question: str,
    top_k: int,
    embedder: EmbeddingProvider,
) -> tuple[list[RetrievedEvidence], AuthenticatedUser] | None:
    """Push cosine + FTS ranking into PostgreSQL to keep Python RAM O(1) and avoid OOM/Swap."""
    if not settings.database_url:
        return None
    SessionLocal = get_read_session_factory() if settings.database_read_url else get_session_factory()
    with SessionLocal() as session:
        bind = session.get_bind()
        if bind is None or bind.dialect.name != "postgresql":
            return None
        tenant = _resolve_tenant_row(session, user, tenant_slug)
        if tenant is None:
            return [], user
        db_user = AuthenticatedUser(
            user_id=user.user_id,
            tenant_id=str(tenant.id),
            role=user.role,
            department=user.department,
            email=user.email,
        )
        repo = DocumentRepository(session)
        if not repo.list_authorized_document_ids(db_user):
            return [], db_user

        t_emb = time.perf_counter()
        try:
            q_vec = embedding_circuit_breaker.call(lambda: embedder.embed([question])[0])
            metrics_collector.record_embedding((time.perf_counter() - t_emb) * 1000.0, error=False)
        except (AIProviderError, CircuitOpenError) as exc:
            metrics_collector.record_embedding((time.perf_counter() - t_emb) * 1000.0, error=True)
            raise LLMUnavailableError(
                "Configured AI embedding provider is unavailable or lacks valid credentials in .env."
            ) from exc

        rows = repo.hybrid_search_pgvector(
            user=db_user,
            query_text=question,
            query_embedding=q_vec,
            top_k=max(top_k * 2, top_k),
            candidate_limit=20,
        )
        bounded_hits: list[RetrievedEvidence] = []
        for rank_idx, row in enumerate(rows, start=1):
            if float(row.get("vector_score") or 0.0) < 0.45 and float(row.get("lexical_score") or 0.0) < 0.2:
                continue
            cand = EvidenceCandidate(
                evidence_id=str(row["chunk_id"]),
                tenant_id=str(tenant.id),
                document_id=str(row["document_id"]),
                source_file=str(row["source_file"]),
                chunk_index=int(row["chunk_index"]),
                content=str(row["content"]),
                start_position=int(row["start_position"]),
                end_position=int(row["end_position"]),
            )
            bounded_hits.append(
                RetrievedEvidence(
                    candidate=cand,
                    vector_score=round(float(row.get("vector_score") or 0.0), 6),
                    lexical_score=round(float(row.get("lexical_score") or 0.0), 6),
                    rrf_score=round(float(row.get("rrf_score") or 0.0), 6),
                    rank=rank_idx,
                )
            )
        return bounded_hits, db_user


def ask_question(
    *,
    question: str,
    top_k: int,
    user: AuthenticatedUser,
    corpus: tuple[EvidenceCandidate, ...],
    llm: LLMProvider,
    use_db: bool = False,
    tenant_slug: str = "abc-corp",
    embedder: EmbeddingProvider | None = None,
    use_cache: bool = False,
    on_stage: Callable[[str, str], None] | None = None,
    conversation_history: list[ConversationTurn] | None = None,
) -> tuple[EvidenceFirstResult, list[RetrievedEvidence], str]:
    """Retrieve only authorized evidence, then generate and verify atomic claims."""
    def _emit(stage: str, msg: str) -> None:
        if on_stage is not None:
            on_stage(stage, msg)

    effective_question = (
        rewrite_conversational_query(question, conversation_history, llm=llm)
        if conversation_history
        else question
    )
    if effective_question != question.strip():
        _emit("rewriting", f"Đã bổ sung ngữ cảnh hội thoại: {effective_question}")

    scope_tenant = tenant_slug if user.tenant_id == DEMO_TENANT_ID else user.tenant_id
    tenant_quota_manager.check_and_consume_query(scope_tenant)
    trace_id = rag_tracer.new_trace_id()

    cache_key = ""
    if use_cache:
        with rag_tracer.start_span(trace_id=trace_id, name="rag.cache", tenant_id=scope_tenant):
            cache_key = rag_answer_cache.build_key(
                tenant_id=scope_tenant,
                role=user.role,
                department=user.department,
                use_db=use_db,
                top_k=top_k,
                question=effective_question,
                llm_key=getattr(llm, "llm_model", type(llm).__name__),
                tenant_version=rag_answer_cache.get_tenant_version(scope_tenant),
            )
            cached = rag_answer_cache.get(cache_key)
            if cached is not None:
                _emit("cached", "Đã tìm thấy câu trả lời đã kiểm chứng trong cache.")
                return cached

    _emit("retrieving", "Đang truy xuất tài liệu được phân quyền...")
    query_embedding: list[float] | None = None
    active_candidates: list[EvidenceCandidate] | tuple[EvidenceCandidate, ...] = corpus
    data_source = "in_memory"
    min_lex = MIN_LEXICAL_SCORE
    min_vec = 0.0

    effective_user = user
    hits: list[RetrievedEvidence] | None = None
    if use_db and settings.database_url:
        data_source = "postgresql_pgvector"
        active_embedder = embedder or get_embedder()
        pushed = _search_db_pgvector_bounded(
            user=user,
            tenant_slug=tenant_slug,
            question=effective_question,
            top_k=top_k,
            embedder=active_embedder,
        )
        if pushed is not None:
            hits, effective_user = pushed
        else:
            active_candidates, effective_user = _fetch_db_candidates(user=user, tenant_slug=tenant_slug)
            if active_candidates:
                t_emb = time.perf_counter()
                try:
                    query_embedding = embedding_circuit_breaker.call(lambda: active_embedder.embed([effective_question])[0])
                    metrics_collector.record_embedding((time.perf_counter() - t_emb) * 1000.0, error=False)
                except (AIProviderError, CircuitOpenError) as exc:
                    metrics_collector.record_embedding((time.perf_counter() - t_emb) * 1000.0, error=True)
                    raise LLMUnavailableError(
                        "Configured AI embedding provider is unavailable or lacks valid credentials in .env."
                    ) from exc
                min_lex = 0.2
                min_vec = 0.45

    if hits is None:
        with rag_tracer.start_span(trace_id=trace_id, name="rag.retrieval", tenant_id=scope_tenant):
            hits = retrieve_authorized_hybrid(
                user=effective_user,
                query=effective_question,
                candidates=active_candidates,
                query_embedding=query_embedding,
                top_k=max(top_k * 2, top_k),
                min_lexical_score=min_lex,
                min_vector_score=min_vec,
            )
    _emit("reranking", "Đang xếp hạng lại bằng chứng liên quan nhất...")
    with rag_tracer.start_span(trace_id=trace_id, name="rag.reranker", tenant_id=scope_tenant):
        try:
            active_reranker = get_configured_reranker(
                provider=settings.reranker_provider,
                endpoint_url=settings.reranker_endpoint_url,
                model=settings.reranker_model,
                api_key=settings.reranker_api_key,
            )
            hits = active_reranker.rerank(effective_question, hits, top_k=top_k)
        except Exception:
            # Graceful fallback to Weighted Hybrid RRF order if reranker fails
            hits = hits[:top_k]
    evidence = [hit.candidate for hit in hits]

    _emit("generating", "Đang tạo câu trả lời và kiểm chứng trích dẫn...")
    t_llm = time.perf_counter()
    try:
        with rag_tracer.start_span(trace_id=trace_id, name="rag.llm_and_verifier", tenant_id=scope_tenant):
            result = llm_circuit_breaker.call(
                lambda: answer_with_evidence_verification(question=effective_question, evidence=evidence, llm=llm)
            )
        metrics_collector.record_llm((time.perf_counter() - t_llm) * 1000.0, error=False)
    except (AIProviderError, CircuitOpenError) as exc:
        metrics_collector.record_llm((time.perf_counter() - t_llm) * 1000.0, error=True)
        raise LLMUnavailableError(
            "Configured AI provider is unavailable or lacks valid credentials in .env."
        ) from exc
    except (json.JSONDecodeError, ValueError) as exc:
        metrics_collector.record_llm((time.perf_counter() - t_llm) * 1000.0, error=True)
        raise LLMOutputError("LLM returned output that is not valid structured JSON claims.") from exc
    metrics_collector.record_rag_outcome(result.status)
    in_tokens = estimate_token_count(question) + sum(estimate_token_count(e.content) for e in evidence)
    out_tokens = estimate_token_count(result.answer)
    cost_est = estimate_llm_operation_cost(
        model_name=getattr(llm, "llm_model", settings.gemini_llm_model),
        input_tokens=in_tokens,
        output_tokens=out_tokens,
    )
    metrics_collector.record_token_cost(
        llm_input_tokens=in_tokens,
        llm_output_tokens=out_tokens,
        estimated_cost_usd=cost_est.estimated_total_cost_usd,
    )
    if user.user_id.startswith("apikey:"):
        tenant_api_key_manager.record_spend(
            user.user_id.split(":", 1)[1],
            cost_est.estimated_total_cost_usd,
        )
    tenant_quota_manager.record_spend(scope_tenant, cost_est.estimated_total_cost_usd)
    finops_budget_guard.record_spend(
        scope_tenant,
        cost_est.estimated_total_cost_usd,
        department=user.department,
    )
    if result.status == "insufficient_evidence":
        knowledge_gap_queue.record_gap(
            tenant_id=scope_tenant,
            question=question,
            source_signal="insufficient_evidence",
        )
    tamper_evident_audit_chain.append(
        tenant_id=scope_tenant,
        actor_id=user.user_id,
        action="rag_ask",
        outcome="allow" if result.status != "insufficient_evidence" else "abstain",
        details={"status": result.status, "source_count": result.source_count},
    )
    if use_cache and cache_key and result.status in {"verified", "partially_verified"}:
        rag_answer_cache.set(cache_key, result=result, hits=hits, data_source=data_source)
    return result, hits, data_source
