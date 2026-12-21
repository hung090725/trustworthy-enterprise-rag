"""End-to-end question answering service: authorized retrieval -> LLM claims -> citation verification."""

from functools import lru_cache
import json

from fastapi import Header

from app.ai.factory import create_llm_provider
from app.ai.ollama_client import AIProviderError, LLMProvider
from app.core.config import settings
from app.core.exceptions import LLMOutputError, LLMUnavailableError
from app.core.security import AuthenticatedUser, get_optional_user, require_auth
from app.evaluation.metrics import build_mock_corpus_candidates
from app.rag.evidence_first import EvidenceFirstResult, answer_with_evidence_verification
from app.retrieval.hybrid import EvidenceCandidate, RetrievedEvidence, retrieve_authorized_hybrid

# Demo tenant used when AUTH_ENABLED=false (local learning mode with mock ABC Corporation data only).
DEMO_TENANT_ID = "tenant-abc-demo"
MIN_LEXICAL_SCORE = 0.25


@lru_cache(maxsize=1)
def _load_demo_corpus() -> tuple[EvidenceCandidate, ...]:
    return tuple(build_mock_corpus_candidates(settings.data_dir, tenant_id=DEMO_TENANT_ID))


def get_corpus() -> tuple[EvidenceCandidate, ...]:
    """FastAPI dependency returning the in-memory demo corpus (replaced by PostgreSQL later)."""
    return _load_demo_corpus()


def get_llm() -> LLMProvider:
    """FastAPI dependency returning the configured LLM provider (Gemini default or Ollama)."""
    return create_llm_provider()


def resolve_request_user(
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> AuthenticatedUser:
    """Require a JWT when AUTH_ENABLED=true; otherwise fall back to a read-only demo viewer."""
    if settings.auth_enabled:
        return require_auth(authorization)
    user = get_optional_user(authorization)
    if user is not None:
        return user
    return AuthenticatedUser(user_id="anonymous-demo", tenant_id=DEMO_TENANT_ID, role="viewer")


def ask_question(
    *,
    question: str,
    top_k: int,
    user: AuthenticatedUser,
    corpus: tuple[EvidenceCandidate, ...],
    llm: LLMProvider,
) -> tuple[EvidenceFirstResult, list[RetrievedEvidence]]:
    """Retrieve only authorized evidence, then generate and verify atomic claims."""
    hits = retrieve_authorized_hybrid(
        user=user,
        query=question,
        candidates=corpus,
        query_embedding=None,
        top_k=top_k,
        min_lexical_score=MIN_LEXICAL_SCORE,
    )
    evidence = [hit.candidate for hit in hits]

    try:
        result = answer_with_evidence_verification(question=question, evidence=evidence, llm=llm)
    except AIProviderError as exc:
        raise LLMUnavailableError(
            "Configured AI provider is unavailable or lacks valid credentials in .env."
        ) from exc
    except (json.JSONDecodeError, ValueError) as exc:
        raise LLMOutputError("LLM returned output that is not valid structured JSON claims.") from exc
    return result, hits
