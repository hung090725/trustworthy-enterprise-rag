"""Agentic RAG Workflows: Document Version Diff, Compliance Audit, and Human-in-the-Loop (HITL) Actions."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
import difflib
import re
import threading
import uuid

from app.core.exceptions import AuthorizationError
from app.core.security import AuthenticatedUser
from app.retrieval.hybrid import EvidenceCandidate, retrieve_authorized_hybrid

_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?\n])\s+")
_NUM_RE = re.compile(r"\b\d+(?:[.,]\d+)?\b")
_NEG_WORDS = ("không được", "cấm", "nghiêm cấm", "từ chối", "not allowed", "prohibited", "never")


@dataclass(frozen=True)
class DiffClauseItem:
    change_type: str  # added | removed | modified
    old_clause: str
    new_clause: str


def compare_document_versions(
    *,
    old_label: str,
    new_label: str,
    old_text: str,
    new_text: str,
) -> dict[str, object]:
    """Compare two policy/contract versions and summarize clause-level changes & impact."""
    old_lines = [line.strip() for line in old_text.splitlines() if line.strip()]
    new_lines = [line.strip() for line in new_text.splitlines() if line.strip()]
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines)
    changes: list[DiffClauseItem] = []

    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        if tag == "replace":
            for idx in range(max(i2 - i1, j2 - j1)):
                o = old_lines[i1 + idx] if (i1 + idx) < i2 else ""
                n = new_lines[j1 + idx] if (j1 + idx) < j2 else ""
                changes.append(DiffClauseItem(change_type="modified" if (o and n) else ("removed" if o else "added"), old_clause=o, new_clause=n))
        elif tag == "delete":
            for o in old_lines[i1:i2]:
                changes.append(DiffClauseItem(change_type="removed", old_clause=o, new_clause=""))
        elif tag == "insert":
            for n in new_lines[j1:j2]:
                changes.append(DiffClauseItem(change_type="added", old_clause="", new_clause=n))

    similarity = round(matcher.ratio(), 4)
    numeric_changes = [
        c for c in changes
        if (_NUM_RE.findall(c.old_clause) != _NUM_RE.findall(c.new_clause))
    ]
    return {
        "old_label": old_label,
        "new_label": new_label,
        "similarity_ratio": similarity,
        "total_changes": len(changes),
        "numeric_impact_count": len(numeric_changes),
        "changes": [
            {
                "change_type": c.change_type,
                "old_clause": c.old_clause,
                "new_clause": c.new_clause,
            }
            for c in changes
        ],
        "impact_summary": (
            f"Phát hiện {len(changes)} thay đổi giữa '{old_label}' và '{new_label}', "
            f"trong đó có {len(numeric_changes)} thay đổi liên quan đến con số/định mức."
        ),
    }


def run_compliance_audit(
    *,
    draft_text: str,
    user: AuthenticatedUser,
    candidates: tuple[EvidenceCandidate, ...] | list[EvidenceCandidate],
    top_k: int = 3,
) -> dict[str, object]:
    """Audit a draft policy/document against authorized enterprise rules with exact citations."""
    clauses = [c.strip() for c in _SENTENCE_SPLIT_RE.split(draft_text) if len(c.strip()) >= 8]
    findings: list[dict[str, object]] = []
    violations = 0

    for clause in clauses[:20]:
        hits = retrieve_authorized_hybrid(
            user=user,
            query=clause,
            candidates=candidates,
            query_embedding=None,
            top_k=top_k,
            min_lexical_score=0.1,
            min_vector_score=0.0,
        )
        if not hits:
            findings.append(
                {
                    "draft_clause": clause,
                    "status": "needs_review",
                    "reason": "Không tìm thấy quy định chuẩn tương ứng trong phạm vi quyền hiện tại.",
                    "reference_source": None,
                    "reference_quote": None,
                }
            )
            continue

        top_hit = hits[0].candidate
        clause_nums = {n.replace(",", ".") for n in _NUM_RE.findall(clause)}
        ref_nums = {n.replace(",", ".") for n in _NUM_RE.findall(top_hit.content)}
        clause_neg = any(w in clause.lower() for w in _NEG_WORDS)
        ref_neg = any(w in top_hit.content.lower() for w in _NEG_WORDS)

        if (clause_nums and ref_nums and not clause_nums.issubset(ref_nums)) or (clause_neg != ref_neg):
            violations += 1
            status = "non_compliant"
            reason = (
                "Mâu thuẫn số liệu/định mức hoặc tính phủ định so với quy định chuẩn."
            )
        else:
            status = "compliant"
            reason = "Phù hợp với quy định hiện hành được phép truy cập."

        findings.append(
            {
                "draft_clause": clause,
                "status": status,
                "reason": reason,
                "reference_source": f"{top_hit.source_file}#chunk-{top_hit.chunk_index}",
                "reference_quote": top_hit.content[:280],
            }
        )

    return {
        "total_clauses_checked": len(findings),
        "violation_count": violations,
        "overall_status": "non_compliant" if violations > 0 else ("compliant" if findings else "needs_review"),
        "findings": findings,
    }


@dataclass(frozen=True)
class HitlActionRecord:
    action_id: str
    tenant_id: str
    user_id: str
    action_type: str  # it_helpdesk_ticket | leave_request
    title: str
    payload: dict[str, object]
    status: str  # pending_approval | approved_executed | rejected
    created_at: str
    decided_at: str | None = None
    decision_comment: str | None = None


class HitlActionStore:
    """Thread-safe Human-in-the-Loop draft/approval workflow store scoped strictly per tenant & user."""

    VALID_TYPES = frozenset({"it_helpdesk_ticket", "leave_request"})

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._actions: dict[str, HitlActionRecord] = {}

    def create_draft(
        self,
        *,
        user: AuthenticatedUser,
        action_type: str,
        title: str,
        payload: dict[str, object],
    ) -> HitlActionRecord:
        clean_type = action_type.strip().lower()
        if clean_type not in self.VALID_TYPES:
            raise ValueError(f"Unsupported action_type '{action_type}'. Allowed: {sorted(self.VALID_TYPES)}")
        record = HitlActionRecord(
            action_id=str(uuid.uuid4()),
            tenant_id=user.tenant_id,
            user_id=user.user_id,
            action_type=clean_type,
            title=title.strip(),
            payload=dict(payload),
            status="pending_approval",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._actions[record.action_id] = record
        return record

    def confirm(
        self,
        *,
        user: AuthenticatedUser,
        action_id: str,
        decision: str,
        comment: str | None = None,
    ) -> HitlActionRecord:
        clean_dec = decision.strip().lower()
        if clean_dec not in {"approve", "reject"}:
            raise ValueError("decision must be 'approve' or 'reject'.")
        with self._lock:
            current = self._actions.get(action_id)
            if current is None or current.tenant_id != user.tenant_id:
                raise KeyError(f"Action '{action_id}' not found in current tenant.")
            if current.user_id != user.user_id and user.role not in {"org_admin", "super_admin"}:
                raise AuthorizationError("Only the drafting user or an organization admin can confirm this action.")
            if current.status != "pending_approval":
                raise ValueError(f"Action '{action_id}' already finalized with status '{current.status}'.")
            updated = replace(
                current,
                status="approved_executed" if clean_dec == "approve" else "rejected",
                decided_at=datetime.now(timezone.utc).isoformat(),
                decision_comment=comment.strip() if comment else None,
            )
            self._actions[action_id] = updated
            return updated

    def get(self, action_id: str) -> HitlActionRecord | None:
        with self._lock:
            return self._actions.get(action_id)


hitl_action_store = HitlActionStore()
