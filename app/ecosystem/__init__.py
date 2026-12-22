"""Open Integration Ecosystem: SSRF-Safe Signed Outbound Webhooks, Delivery Ledger & Skill Marketplace."""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import ipaddress
import json
import threading
import time
from urllib.parse import urlparse
import uuid

import httpx

SUPPORTED_WEBHOOK_EVENTS: tuple[str, ...] = (
    "document.indexed",
    "contradiction.detected",
    "knowledge_gap.flagged",
    "security.alert",
)

_BLOCKED_HOSTNAMES = frozenset({"localhost", "localhost.localdomain", "metadata.google.internal"})


def validate_webhook_target_url(target_url: str, *, allow_http_in_dev: bool = False) -> str:
    """Validate outbound webhook URL against SSRF (blocks loopback, link-local, metadata, RFC1918)."""
    cleaned = target_url.strip()
    parsed = urlparse(cleaned)
    allowed_schemes = {"https", "http"} if allow_http_in_dev else {"https"}
    if parsed.scheme not in allowed_schemes or not parsed.hostname:
        raise ValueError("Webhook target_url must be a valid HTTPS URL.")
    host = parsed.hostname.lower().strip(".")
    if host in _BLOCKED_HOSTNAMES or host.endswith(".metadata.internal") or host.endswith(".local"):
        raise ValueError(f"Webhook host '{host}' is blocked by SSRF policy.")
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
            raise ValueError(f"Webhook IP '{host}' is blocked by SSRF policy.")
    except ValueError as exc:
        if "SSRF policy" in str(exc):
            raise
    return cleaned


@dataclass(frozen=True)
class OutboundWebhookSubscription:
    webhook_id: str
    tenant_id: str
    target_url: str
    event_types: tuple[str, ...]
    secret: str
    created_at: str


@dataclass(frozen=True)
class WebhookDeliveryRecord:
    delivery_id: str
    webhook_id: str
    tenant_id: str
    event_type: str
    target_url: str
    status_code: int | None
    delivered: bool
    attempts: int
    error: str | None
    timestamp: str


class OutboundWebhookManager:
    def __init__(self, max_deliveries: int = 500) -> None:
        self._lock = threading.Lock()
        self._subs: dict[str, OutboundWebhookSubscription] = {}
        self._deliveries: deque[WebhookDeliveryRecord] = deque(maxlen=max_deliveries)

    def register(
        self,
        *,
        tenant_id: str,
        target_url: str,
        event_types: list[str],
        secret: str,
        allow_http_in_dev: bool = False,
    ) -> OutboundWebhookSubscription:
        safe_url = validate_webhook_target_url(target_url, allow_http_in_dev=allow_http_in_dev)
        clean_events = tuple(e for e in event_types if e in SUPPORTED_WEBHOOK_EVENTS)
        if not clean_events:
            raise ValueError(f"event_types must include at least one of {SUPPORTED_WEBHOOK_EVENTS}")
        sub = OutboundWebhookSubscription(
            webhook_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            target_url=safe_url,
            event_types=clean_events,
            secret=secret,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._subs[sub.webhook_id] = sub
        return sub

    def unregister(self, *, tenant_id: str, webhook_id: str) -> bool:
        with self._lock:
            sub = self._subs.get(webhook_id)
            if sub is None or sub.tenant_id != tenant_id:
                return False
            del self._subs[webhook_id]
            return True

    def list_for_tenant(self, tenant_id: str) -> list[dict[str, object]]:
        with self._lock:
            items = [s for s in self._subs.values() if s.tenant_id == tenant_id]
        out = []
        for s in items:
            d = asdict(s)
            d.pop("secret", None)
            out.append(d)
        return out

    def list_deliveries(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, object]]:
        with self._lock:
            items = [asdict(d) for d in self._deliveries if d.tenant_id == tenant_id]
        return items[-limit:]

    @staticmethod
    def sign_payload(
        secret: str,
        payload: dict[str, object],
        *,
        timestamp: int | None = None,
    ) -> tuple[bytes, str]:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        if timestamp is not None:
            signed_bytes = f"{timestamp}.".encode("utf-8") + body
        else:
            signed_bytes = body
        sig = "sha256=" + hmac.new(secret.encode("utf-8"), signed_bytes, hashlib.sha256).hexdigest()
        return body, sig

    @staticmethod
    def verify_signed_payload(
        secret: str,
        body: bytes,
        signature: str,
        *,
        timestamp: int,
        now: int | None = None,
        max_skew_seconds: int = 300,
    ) -> bool:
        """Verify timestamped HMAC-SHA256 webhook signature and reject replay outside skew window."""
        current = int(time.time()) if now is None else int(now)
        if abs(current - int(timestamp)) > max_skew_seconds:
            return False
        signed_bytes = f"{int(timestamp)}.".encode("utf-8") + body
        expected = "sha256=" + hmac.new(secret.encode("utf-8"), signed_bytes, hashlib.sha256).hexdigest()
        return hmac.compare_digest(expected, signature.strip())

    def dispatch_event(
        self,
        *,
        tenant_id: str,
        event_type: str,
        data: dict[str, object],
        http_client: httpx.Client | None = None,
        max_retries: int = 2,
    ) -> list[WebhookDeliveryRecord]:
        """Deliver signed outbound webhooks to matching tenant subscriptions with bounded retries."""
        with self._lock:
            targets = [
                s
                for s in self._subs.values()
                if s.tenant_id == tenant_id and event_type in s.event_types
            ]
        records: list[WebhookDeliveryRecord] = []
        if not targets:
            return records

        owned_client = http_client is None
        client = http_client or httpx.Client(timeout=httpx.Timeout(10.0), trust_env=False)
        try:
            for sub in targets:
                ts = int(time.time())
                envelope = {
                    "event_type": event_type,
                    "tenant_id": tenant_id,
                    "timestamp": ts,
                    "data": data,
                }
                body, sig = self.sign_payload(sub.secret, envelope, timestamp=ts)
                headers = {
                    "Content-Type": "application/json",
                    "X-RAG-Event": event_type,
                    "X-RAG-Timestamp": str(ts),
                    "X-RAG-Signature": sig,
                }
                status_code: int | None = None
                delivered = False
                err_msg: str | None = None
                attempts = 0
                for attempt in range(1, max(1, max_retries + 1) + 1):
                    attempts = attempt
                    try:
                        resp = client.post(sub.target_url, content=body, headers=headers)
                        status_code = resp.status_code
                        if 200 <= resp.status_code < 300:
                            delivered = True
                            err_msg = None
                            break
                        err_msg = f"HTTP {resp.status_code}"
                    except httpx.HTTPError as exc:
                        err_msg = type(exc).__name__
                rec = WebhookDeliveryRecord(
                    delivery_id=str(uuid.uuid4()),
                    webhook_id=sub.webhook_id,
                    tenant_id=tenant_id,
                    event_type=event_type,
                    target_url=sub.target_url,
                    status_code=status_code,
                    delivered=delivered,
                    attempts=attempts,
                    error=err_msg,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
                with self._lock:
                    self._deliveries.append(rec)
                records.append(rec)
        finally:
            if owned_client:
                client.close()
        return records

    @staticmethod
    def build_cloudevent_envelope(
        *,
        event_type: str,
        tenant_id: str,
        subject: str,
        data: dict[str, object],
        source: str = "/trustworthy-enterprise-rag/gateway",
    ) -> dict[str, object]:
        """Build CNCF CloudEvents 1.0 envelope for SIEM, Jira, and ServiceNow event pipelines."""
        return {
            "specversion": "1.0",
            "id": str(uuid.uuid4()),
            "source": source,
            "type": f"com.fpt.rag.{event_type}",
            "subject": subject,
            "time": datetime.now(timezone.utc).isoformat(),
            "datacontenttype": "application/json",
            "tenantid": tenant_id,
            "data": data,
        }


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
    {
        "skill_id": "fpt_spec_to_testcase",
        "department": "engineering",
        "name": "FPT Spec-to-TestCase & Jira CSV",
        "description": "Đọc đặc tả đa ngôn ngữ JA/EN/VI, phân tích ảnh hưởng và xuất Test Case Excel/Jira CSV.",
        "recommended_endpoint": "/api/v1/solutions/fpt/spec-to-testcases",
    },
)

outbound_webhook_manager = OutboundWebhookManager()
