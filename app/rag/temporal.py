"""Temporal & Policy-Aware RAG: Versioned Policy vs Time-Bounded Event, as_of_date Injection & Version Diff."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import difflib
from typing import Literal

DocumentLifecycleType = Literal["VERSIONED_POLICY", "TIME_BOUNDED_EVENT"]


@dataclass(frozen=True)
class FreshnessStatus:
    status: str  # active | expired | upcoming | superseded
    priority_boost: float
    staleness_warning: str | None


@dataclass(frozen=True)
class TemporalEvaluation:
    lifecycle_type: DocumentLifecycleType
    status: str  # active | expired | upcoming | superseded
    score_multiplier: float
    is_eligible: bool
    as_of_iso: str
    staleness_warning: str | None


def _coerce_utc(dt: datetime | date | None) -> datetime | None:
    if dt is None:
        return None
    if isinstance(dt, datetime):
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return datetime(dt.year, dt.month, dt.day, tzinfo=timezone.utc)


def evaluate_document_freshness(
    *,
    effective_from: datetime | None = None,
    effective_to: datetime | None = None,
    is_superseded: bool = False,
    as_of: datetime | None = None,
) -> FreshnessStatus:
    """Evaluate policy document validity window and emit staleness warning if outdated."""
    now = _coerce_utc(as_of) or datetime.now(timezone.utc)
    eff_from = _coerce_utc(effective_from)
    eff_to = _coerce_utc(effective_to)
    if is_superseded:
        return FreshnessStatus(
            status="superseded",
            priority_boost=-0.15,
            staleness_warning="Tài liệu này đã bị thay thế bởi phiên bản mới hơn.",
        )
    if eff_to is not None and eff_to < now:
        return FreshnessStatus(
            status="expired",
            priority_boost=-0.2,
            staleness_warning=f"Cảnh báo: Tài liệu đã hết hiệu lực từ {eff_to.date().isoformat()}.",
        )
    if eff_from is not None and eff_from > now:
        return FreshnessStatus(
            status="upcoming",
            priority_boost=-0.05,
            staleness_warning=f"Lưu ý: Tài liệu chỉ có hiệu lực từ {eff_from.date().isoformat()}.",
        )
    return FreshnessStatus(status="active", priority_boost=0.05, staleness_warning=None)


def evaluate_temporal_lifecycle(
    *,
    lifecycle_type: DocumentLifecycleType = "VERSIONED_POLICY",
    valid_from: datetime | date | None = None,
    valid_to: datetime | date | None = None,
    superseded_by_doc_id: str | None = None,
    as_of_date: datetime | date | None = None,
) -> TemporalEvaluation:
    """Evaluate VERSIONED_POLICY vs TIME_BOUNDED_EVENT at `as_of_date`.

    - VERSIONED_POLICY: strictly enforces supersession chain (`superseded_by_doc_id`) and validity window.
    - TIME_BOUNDED_EVENT: applies ×1.2 retrieval boost ONLY while inside `[valid_from, valid_to]`.
    """
    ref = _coerce_utc(as_of_date) or datetime.now(timezone.utc)
    v_from = _coerce_utc(valid_from)
    v_to = _coerce_utc(valid_to)
    ref_iso = ref.date().isoformat()

    if lifecycle_type == "VERSIONED_POLICY" and superseded_by_doc_id:
        return TemporalEvaluation(
            lifecycle_type=lifecycle_type,
            status="superseded",
            score_multiplier=0.0,
            is_eligible=False,
            as_of_iso=ref_iso,
            staleness_warning=f"Văn bản đã bị thay thế bởi phiên bản '{superseded_by_doc_id}'.",
        )
    if v_to is not None and ref > v_to:
        return TemporalEvaluation(
            lifecycle_type=lifecycle_type,
            status="expired",
            score_multiplier=0.0,
            is_eligible=False,
            as_of_iso=ref_iso,
            staleness_warning=f"Hết hiệu lực từ {v_to.date().isoformat()} (trước mốc truy vấn {ref_iso}).",
        )
    if v_from is not None and ref < v_from:
        return TemporalEvaluation(
            lifecycle_type=lifecycle_type,
            status="upcoming",
            score_multiplier=0.5 if lifecycle_type == "VERSIONED_POLICY" else 0.0,
            is_eligible=False,
            as_of_iso=ref_iso,
            staleness_warning=f"Chưa có hiệu lực tại {ref_iso} (chỉ áp dụng từ {v_from.date().isoformat()}).",
        )

    multiplier = 1.2 if lifecycle_type == "TIME_BOUNDED_EVENT" else 1.0
    return TemporalEvaluation(
        lifecycle_type=lifecycle_type,
        status="active",
        score_multiplier=multiplier,
        is_eligible=True,
        as_of_iso=ref_iso,
        staleness_warning=None,
    )


def build_temporal_system_directive(as_of_date: datetime | date | None = None) -> str:
    """Inject explicit `as_of_date` temporal grounding instruction into the LLM system prompt."""
    ref = _coerce_utc(as_of_date) or datetime.now(timezone.utc)
    iso = ref.date().isoformat()
    return (
        f"TEMPORAL GROUNDING RULE (as_of_date={iso}): "
        f"Evaluate all policies, laws, administrative units, and deadlines strictly as of {iso}. "
        "ALWAYS prioritize authorized retrieved evidence over pre-training parametric memory. "
        "If an older superseded version and a newer active version both appear, state the active version first "
        "and explicitly flag the superseded version."
    )


def generate_policy_version_diff(
    *,
    old_title: str,
    old_text: str,
    new_title: str,
    new_text: str,
    max_rows: int = 20,
) -> dict[str, object]:
    """Generate a structured Markdown Version Diff table when two policy versions are both relevant."""
    old_lines = [line.strip() for line in old_text.splitlines() if line.strip()]
    new_lines = [line.strip() for line in new_text.splitlines() if line.strip()]
    sm = difflib.SequenceMatcher(a=old_lines, b=new_lines)

    changes: list[dict[str, str]] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        changes.append(
            {
                "change_type": tag,
                "old_excerpt": " ".join(old_lines[i1:i2])[:240],
                "new_excerpt": " ".join(new_lines[j1:j2])[:240],
            }
        )
        if len(changes) >= max_rows:
            break

    md_lines = [
        f"### Bảng đối chiếu thay đổi phiên bản: `{old_title}` → `{new_title}`",
        "",
        "| Loại thay đổi | Phiên bản cũ | Phiên bản mới |",
        "| :--- | :--- | :--- |",
    ]
    for ch in changes:
        o = ch["old_excerpt"].replace("|", "\\|") or "*(không có)*"
        n = ch["new_excerpt"].replace("|", "\\|") or "*(đã bãi bỏ)*"
        md_lines.append(f"| `{ch['change_type']}` | {o} | {n} |")
    if not changes:
        md_lines.append("| `unchanged` | *(Không có khác biệt nội dung)* | *(Không có khác biệt nội dung)* |")

    return {
        "old_title": old_title,
        "new_title": new_title,
        "total_changes": len(changes),
        "changes": changes,
        "markdown_table": "\n".join(md_lines),
    }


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
    from sqlalchemy import or_, select
    from sqlalchemy.orm import aliased
    from app.db.models import Document

    now = _coerce_utc(as_of) or datetime.now(timezone.utc)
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
