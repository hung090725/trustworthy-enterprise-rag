"""Pydantic schemas for Evidence-first citation verification endpoints."""

from pydantic import BaseModel, Field, field_validator


class EvidenceBlockSchema(BaseModel):
    evidence_id: str = Field(..., min_length=1, max_length=128)
    source_file: str = Field(..., min_length=1, max_length=255)
    chunk_index: int = Field(..., ge=0)
    content: str = Field(..., min_length=1)
    start_position: int = Field(..., ge=0)
    end_position: int = Field(..., gt=0)


class ClaimDraftSchema(BaseModel):
    statement: str = Field(..., min_length=1)
    evidence_id: str = Field(..., max_length=128)
    quote: str = Field(default="")


class VerifyClaimsRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    evidence: list[EvidenceBlockSchema] = Field(default_factory=list)
    claims: list[ClaimDraftSchema] = Field(default_factory=list)


class VerifiedCitationSchema(BaseModel):
    statement: str
    evidence_id: str
    quote: str
    verified: bool
    reason: str
    document_id: str | None = None
    document_version_id: str | None = None
    source_file: str | None = None
    source_location: str | None = None
    chunk_index: int | None = None
    start_position: int | None = None
    end_position: int | None = None
    evidence_type: str = "direct_evidence"


class VerifyClaimsResponse(BaseModel):
    question: str
    status: str
    answer: str
    verification_ratio: float
    verified_claims: list[VerifiedCitationSchema]
    rejected_claims: list[VerifiedCitationSchema]
    has_contradiction: bool = False
    contradiction_note: str | None = None
    source_count: int = 0


class ConversationTurnSchema(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=4000)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=3, ge=1, le=10)
    use_db: bool = Field(default=False, description="Query PostgreSQL + pgvector instead of in-memory demo corpus")
    tenant_slug: str = Field(default="abc-corp", min_length=1, max_length=64)
    conversation_id: str | None = Field(default=None, max_length=64, description="Optional existing conversation ID for multi-turn context")
    history: list[ConversationTurnSchema] = Field(default_factory=list, max_length=12, description="Optional recent turns for query rewriting")

    @field_validator("question")
    @classmethod
    def _reject_blank_question(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("question must not be blank")
        return stripped


class RetrievedEvidenceSchema(BaseModel):
    evidence_id: str
    source_file: str
    chunk_index: int
    start_position: int
    end_position: int
    lexical_score: float
    vector_score: float
    rrf_score: float
    rank: int


class AskResponse(VerifyClaimsResponse):
    retrieved_evidence: list[RetrievedEvidenceSchema]
    data_source: str = "in_memory"
    active_tenant: str = ""
    active_role: str = ""
    active_department: str | None = None
    conversation_id: str | None = None
    message_id: str | None = None
    rewritten_question: str | None = None


class FeedbackRequest(BaseModel):
    message_id: str = Field(..., min_length=1, max_length=64)
    rating: int = Field(..., description="+1 for helpful, -1 for inaccurate")
    comment: str | None = Field(default=None, max_length=500)

    @field_validator("rating")
    @classmethod
    def _validate_rating(cls, value: int) -> int:
        if value not in (-1, 1):
            raise ValueError("rating must be 1 or -1")
        return value


class DocumentDiffRequest(BaseModel):
    old_label: str = Field(default="Phiên bản 2026", min_length=1, max_length=120)
    new_label: str = Field(default="Phiên bản 2027", min_length=1, max_length=120)
    old_text: str = Field(..., min_length=1, max_length=50000)
    new_text: str = Field(..., min_length=1, max_length=50000)


class ComplianceAuditRequest(BaseModel):
    draft_text: str = Field(..., min_length=1, max_length=20000)
    top_k: int = Field(default=3, ge=1, le=10)


class HitlDraftRequest(BaseModel):
    action_type: str = Field(..., pattern="^(it_helpdesk_ticket|leave_request)$")
    title: str = Field(..., min_length=3, max_length=200)
    payload: dict[str, object] = Field(default_factory=dict)


class HitlConfirmRequest(BaseModel):
    decision: str = Field(..., pattern="^(approve|reject)$")
    comment: str | None = Field(default=None, max_length=500)


class GraphQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=500)
    max_hops: int = Field(default=3, ge=1, le=5)


class GovernedSqlRequest(BaseModel):
    sql: str = Field(..., min_length=6, max_length=4000)
    max_rows: int = Field(default=50, ge=1, le=200)


class DemoProfileSchema(BaseModel):
    id: str
    label: str
    tenant_slug: str
    role: str
    department: str | None = None
    description: str
