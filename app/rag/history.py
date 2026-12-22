"""PostgreSQL persistence for RAG Conversations, Messages, Citations, and User Feedback."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import AuthenticatedUser
from app.db.models import Citation, Conversation, Feedback, Message
from app.db.session import set_tenant_context
from app.rag.evidence_first import EvidenceFirstResult


def _opt_uuid(val: str | None) -> uuid.UUID | None:
    if not val:
        return None
    try:
        return uuid.UUID(str(val))
    except ValueError:
        return None


def _bind_pg_rls(session: Session, tenant_id: uuid.UUID) -> None:
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        set_tenant_context(session, str(tenant_id))


def save_rag_interaction(
    session: Session,
    *,
    user: AuthenticatedUser,
    question: str,
    result: EvidenceFirstResult,
    conversation_id: str | None = None,
) -> tuple[str, str]:
    """Persist user question, assistant verified answer, and citations under tenant isolation."""
    tid = uuid.UUID(user.tenant_id)
    uid = _opt_uuid(user.user_id)
    _bind_pg_rls(session, tid)

    conv: Conversation | None = None
    cid = _opt_uuid(conversation_id)
    if cid is not None:
        conv = session.execute(
            select(Conversation).where(Conversation.id == cid, Conversation.tenant_id == tid)
        ).scalar_one_or_none()
    if conv is None:
        conv = Conversation(
            id=uuid.uuid4(),
            tenant_id=tid,
            user_id=uid,
            title=question.strip()[:120] or "Hội thoại mới",
        )
        session.add(conv)
        session.flush()

    user_msg = Message(
        id=uuid.uuid4(),
        tenant_id=tid,
        conversation_id=conv.id,
        role="user",
        content=question,
    )
    assistant_msg = Message(
        id=uuid.uuid4(),
        tenant_id=tid,
        conversation_id=conv.id,
        role="assistant",
        content=result.answer,
        status=result.status,
        verification_ratio=result.verification_ratio,
    )
    session.add_all([user_msg, assistant_msg])
    session.flush()

    for c in list(result.verified_claims) + list(result.rejected_claims):
        session.add(
            Citation(
                id=uuid.uuid4(),
                tenant_id=tid,
                message_id=assistant_msg.id,
                chunk_id=_opt_uuid(c.evidence_id),
                document_id=_opt_uuid(c.document_id),
                source_file=c.source_file or "unknown",
                chunk_index=c.chunk_index if c.chunk_index is not None else 0,
                quoted_text=c.quote,
                start_position=c.start_position if c.start_position is not None else 0,
                end_position=c.end_position if c.end_position is not None else 0,
                verified=c.verified,
                verification_reason=c.reason,
            )
        )

    session.commit()
    return str(conv.id), str(assistant_msg.id)


def get_conversation_turns(
    session: Session,
    *,
    user: AuthenticatedUser,
    conversation_id: str,
    limit: int = 6,
) -> list[dict[str, str]]:
    """Fetch recent (role, content) turns for a conversation strictly isolated by tenant_id."""
    tid = _opt_uuid(user.tenant_id)
    cid = _opt_uuid(conversation_id)
    if tid is None or cid is None:
        return []
    _bind_pg_rls(session, tid)
    rows = session.execute(
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Message.tenant_id == tid,
            Message.conversation_id == cid,
        )
        .order_by(Message.created_at.desc())
        .limit(max(1, limit))
    ).scalars().all()
    return [{"role": r.role, "content": r.content} for r in reversed(rows)]


def list_chat_history(
    session: Session,
    *,
    user: AuthenticatedUser,
    limit: int = 10,
) -> list[dict[str, object]]:
    """Return recent assistant answers + questions for the caller's tenant (and user if UUID)."""
    tid = uuid.UUID(user.tenant_id)
    uid = _opt_uuid(user.user_id)
    _bind_pg_rls(session, tid)

    stmt = (
        select(Message)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(Message.tenant_id == tid, Message.role == "assistant")
        .order_by(Message.created_at.desc())
        .limit(limit)
    )
    if uid is not None:
        stmt = stmt.where(Conversation.user_id == uid)

    rows = session.execute(stmt).scalars().all()
    items: list[dict[str, object]] = []
    for m in rows:
        q_row = session.execute(
            select(Message.content)
            .where(
                Message.conversation_id == m.conversation_id,
                Message.role == "user",
                Message.created_at <= m.created_at,
            )
            .order_by(Message.created_at.desc())
            .limit(1)
        ).scalar_one_or_none()
        items.append(
            {
                "conversation_id": str(m.conversation_id),
                "message_id": str(m.id),
                "question": q_row or "",
                "status": m.status or "verified",
                "answer": m.content,
                "verification_ratio": m.verification_ratio,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
        )
    return items


def save_message_feedback(
    session: Session,
    *,
    user: AuthenticatedUser,
    message_id: str,
    rating: int,
    comment: str | None = None,
) -> str:
    """Persist +1/-1 user feedback for a verified assistant message."""
    tid = uuid.UUID(user.tenant_id)
    mid = uuid.UUID(message_id)
    uid = _opt_uuid(user.user_id)
    _bind_pg_rls(session, tid)

    msg = session.execute(
        select(Message).where(Message.id == mid, Message.tenant_id == tid)
    ).scalar_one_or_none()
    if msg is None:
        raise ValueError("Message not found for feedback.")

    fb = Feedback(
        id=uuid.uuid4(),
        tenant_id=tid,
        message_id=msg.id,
        user_id=uid,
        rating=rating,
        comment=comment[:500] if comment else None,
    )
    session.add(fb)
    session.commit()
    return str(fb.id)
