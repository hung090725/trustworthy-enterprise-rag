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
