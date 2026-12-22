"""Open Integration Ecosystem: Signed Outbound Webhooks & Department Skill Marketplace."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import threading
import uuid

SUPPORTED_WEBHOOK_EVENTS: tuple[str, ...] = (
    "document.indexed",
    "contradiction.detected",
    "knowledge_gap.flagged",
)


@dataclass(frozen=True)
class OutboundWebhookSubscription:
    webhook_id: str
    tenant_id: str
    target_url: str
    event_types: tuple[str, ...]
    secret: str
    created_at: str


class OutboundWebhookManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subs: dict[str, OutboundWebhookSubscription] = {}

    def register(
        self,
        *,
        tenant_id: str,
        target_url: str,
        event_types: list[str],
        secret: str,
    ) -> OutboundWebhookSubscription:
        clean_events = tuple(e for e in event_types if e in SUPPORTED_WEBHOOK_EVENTS)
        if not clean_events:
            raise ValueError(f"event_types must include at least one of {SUPPORTED_WEBHOOK_EVENTS}")
        sub = OutboundWebhookSubscription(
            webhook_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            target_url=target_url.strip(),
            event_types=clean_events,
            secret=secret,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._subs[sub.webhook_id] = sub
        return sub

    def list_for_tenant(self, tenant_id: str) -> list[dict[str, object]]:
        with self._lock:
            items = [s for s in self._subs.values() if s.tenant_id == tenant_id]
        out = []
        for s in items:
            d = asdict(s)
            d.pop("secret", None)
            out.append(d)
        return out

    @staticmethod
    def sign_payload(secret: str, payload: dict[str, object]) -> tuple[bytes, str]:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        sig = "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
        return body, sig


DEPARTMENT_SKILLS: tuple[dict[str, object], ...] = (
    {
        "skill_id": "hr_onboarding_assistant",
        "department": "hr",
        "name": "HR Onboarding Assistant",
        "description": "Giải đáp chế độ nghỉ phép, bảo hiểm và tạo quiz đào tạo nhân viên mới.",
        "recommended_endpoint": "/api/v1/studio/generate-quiz",
    },
    {
        "skill_id": "legal_contract_reviewer",
        "department": "legal",
        "name": "Legal Contract Reviewer",
        "description": "So sánh hợp đồng 2026 vs 2027 và kiểm tra tuân thủ điều khoản.",
        "recommended_endpoint": "/api/v1/rag/workflows/diff",
    },
    {
        "skill_id": "it_incident_responder",
        "department": "it",
        "name": "IT Incident Responder",
        "description": "Tra cứu runbook sự cố P1/P2 và tạo nháp phiếu IT Helpdesk cần phê duyệt.",
        "recommended_endpoint": "/api/v1/rag/workflows/actions/draft",
    },
)

outbound_webhook_manager = OutboundWebhookManager()
