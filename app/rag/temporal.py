"""Temporal & Policy-Aware RAG: Validity windows, Supersession, and Staleness Detection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone


@dataclass(frozen=True)
class FreshnessStatus:
    status: str  # active | expired | upcoming | superseded
    priority_boost: float
    staleness_warning: str | None


def evaluate_document_freshness(
    *,
    effective_from: datetime | None = None,
    effective_to: datetime | None = None,
    is_superseded: bool = False,
    as_of: datetime | None = None,
) -> FreshnessStatus:
    """Evaluate policy document validity window and emit staleness warning if outdated."""
    now = as_of or datetime.now(timezone.utc)
    if is_superseded:
        return FreshnessStatus(
            status="superseded",
            priority_boost=-0.15,
            staleness_warning="Tài liệu này đã bị thay thế bởi phiên bản mới hơn.",
        )
    if effective_to is not None and effective_to < now:
        return FreshnessStatus(
            status="expired",
            priority_boost=-0.2,
            staleness_warning=f"Cảnh báo: Tài liệu đã hết hiệu lực từ {effective_to.date().isoformat()}.",
        )
    if effective_from is not None and effective_from > now:
        return FreshnessStatus(
            status="upcoming",
            priority_boost=-0.05,
            staleness_warning=f"Lưu ý: Tài liệu chỉ có hiệu lực từ {effective_from.date().isoformat()}.",
        )
    return FreshnessStatus(status="active", priority_boost=0.05, staleness_warning=None)


def build_temporal_sql_filter(alias: str = "d") -> str:
    """Return strict SQL WHERE predicate enforcing effective_from/effective_to & non-superseded docs."""
    return (
        f"({alias}.effective_from IS NULL OR {alias}.effective_from <= :as_of) "
        f"AND ({alias}.effective_to IS NULL OR {alias}.effective_to >= :as_of) "
        f"AND NOT EXISTS ("
        f"SELECT 1 FROM documents _newer "
        f"WHERE _newer.supersedes_document_id = {alias}.id "
        f"AND _newer.tenant_id = {alias}.tenant_id "
        f"AND _newer.deleted_at IS NULL)"
    )


def filter_active_documents_in_db(session, *, tenant_id, as_of: datetime | None = None):
    """Query PostgreSQL/SQLite returning only documents currently in effect and not superseded."""
    from sqlalchemy import and_, or_, select
    from sqlalchemy.orm import aliased
    from app.db.models import Document

    now = as_of or datetime.now(timezone.utc)
    newer = aliased(Document)
    superseded_subq = select(newer.id).where(
        newer.supersedes_document_id == Document.id,
        newer.tenant_id == Document.tenant_id,
        newer.deleted_at.is_(None),
    )
    stmt = select(Document).where(
        Document.tenant_id == tenant_id,
        Document.deleted_at.is_(None),
        or_(Document.effective_from.is_(None), Document.effective_from <= now),
        or_(Document.effective_to.is_(None), Document.effective_to >= now),
        ~superseded_subq.exists(),
    )
    return session.execute(stmt).scalars().all()
