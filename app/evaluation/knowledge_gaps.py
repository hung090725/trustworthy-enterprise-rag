"""Knowledge Gap Self-Learning Loop & Human Review Queue (LLMOps)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import re
import threading
import uuid

_STOPWORDS = frozenset(
    {"là", "gì", "của", "và", "cho", "trong", "có", "không", "được", "các", "những", "về", "khi", "nào", "the", "is", "for", "and", "what", "how"}
)


@dataclass(frozen=True)
class KnowledgeGapItem:
    gap_id: str
    tenant_id: str
    question: str
    source_signal: str  # insufficient_evidence | negative_feedback
    topic_cluster: str
    status: str  # pending_review | promoted_to_eval | dismissed
    created_at: str
    promoted_case: dict[str, object] | None = None


def _infer_topic(question: str) -> str:
    tokens = [
        t.lower()
        for t in re.findall(r"\w+", question)
        if len(t) >= 3 and t.lower() not in _STOPWORDS
    ]
    return " ".join(tokens[:3]) if tokens else "general"


class KnowledgeGapQueue:
    """Collects low-rated / abstained queries, clusters missing topics, and promotes to Golden Eval cases."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._items: dict[str, KnowledgeGapItem] = {}

    def record_gap(
        self,
        *,
        tenant_id: str,
        question: str,
        source_signal: str = "insufficient_evidence",
    ) -> KnowledgeGapItem:
        rec = KnowledgeGapItem(
            gap_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            question=question.strip(),
            source_signal=source_signal,
            topic_cluster=_infer_topic(question),
            status="pending_review",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._items[rec.gap_id] = rec
        return rec

    def list_and_cluster(self, tenant_id: str) -> dict[str, object]:
        with self._lock:
            items = [i for i in self._items.values() if i.tenant_id == tenant_id]
        clusters: dict[str, list[dict[str, object]]] = {}
        for it in items:
            clusters.setdefault(it.topic_cluster, []).append(asdict(it))
        ranked_topics = sorted(
            (
                {"topic": topic, "count": len(entries), "items": entries}
                for topic, entries in clusters.items()
            ),
            key=lambda x: -int(x["count"]),
        )
        return {
            "tenant_id": tenant_id,
            "total_gaps": len(items),
            "pending_review_count": sum(1 for i in items if i.status == "pending_review"),
            "topic_clusters": ranked_topics,
        }

    def promote_to_golden_case(
        self,
        *,
        tenant_id: str,
        gap_id: str,
        expected_answer: str,
        expected_document: str,
        expected_role: str = "employee",
    ) -> KnowledgeGapItem:
        with self._lock:
            current = self._items.get(gap_id)
            if current is None or current.tenant_id != tenant_id:
                raise KeyError(f"Knowledge gap '{gap_id}' not found in tenant.")
            golden_case = {
                "case_id": f"gap-{gap_id[:8]}",
                "query": current.question,
                "expected_answer": expected_answer.strip(),
                "expected_document": expected_document.strip(),
                "expected_role": expected_role.strip().lower(),
                "category": "knowledge_gap_promoted",
            }
            updated = replace(current, status="promoted_to_eval", promoted_case=golden_case)
            self._items[gap_id] = updated
            return updated


knowledge_gap_queue = KnowledgeGapQueue()
