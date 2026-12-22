"""Multi-Channel Bot Adapters (Slack, Microsoft Teams, Telegram, Zalo OA) with Platform Auth & Replay Guard."""

from __future__ import annotations

from collections import OrderedDict
import hashlib
import hmac
import threading
import time
from typing import Any

from app.rag.evidence_first import EvidenceFirstResult

SUPPORTED_CHANNELS: tuple[str, ...] = ("slack", "teams", "telegram", "zalo")

CHANNEL_MAX_CHARS: dict[str, int] = {
    "slack": 3000,
    "teams": 4000,
    "telegram": 4096,
    "zalo": 2000,
}


def verify_hmac_sha256(secret: str, body: bytes, signature: str, *, prefix: str = "") -> bool:
    """Verify webhook HMAC-SHA256 signature in constant time."""
    if not secret or not signature:
        return False
    expected = prefix + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def verify_slack_v0_signature(
    signing_secret: str,
    timestamp: str,
    raw_body: bytes,
    signature: str,
    *,
    now: int | None = None,
    max_skew_seconds: int = 300,
) -> bool:
    """Verify official Slack v0 signature (`v0=HMAC_SHA256(secret, 'v0:{ts}:{body}')`) with replay check."""
    if not signing_secret or not timestamp or not signature:
        return False
    try:
        ts_int = int(timestamp.strip())
    except ValueError:
        return False
    current = int(time.time()) if now is None else int(now)
    if abs(current - ts_int) > max_skew_seconds:
        return False
    basestring = f"v0:{ts_int}:".encode("utf-8") + raw_body
    expected = "v0=" + hmac.new(signing_secret.encode("utf-8"), basestring, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


def verify_telegram_secret_token(expected_token: str, provided_token: str) -> bool:
    """Verify Telegram `X-Telegram-Bot-Api-Secret-Token` header in constant time."""
    if not expected_token or not provided_token:
        return False
    return hmac.compare_digest(expected_token.strip(), provided_token.strip())


def verify_zalo_oa_mac(app_id: str, raw_body: bytes, timestamp: str, oa_secret: str, provided_mac: str) -> bool:
    """Verify Zalo OA webhook MAC: `mac=SHA256(appId + data + timeStamp + OAsecretKey)`."""
    if not app_id or not timestamp or not oa_secret or not provided_mac:
        return False
    raw = app_id.encode("utf-8") + raw_body + timestamp.encode("utf-8") + oa_secret.encode("utf-8")
    expected = "mac=" + hashlib.sha256(raw).hexdigest()
    return hmac.compare_digest(expected, provided_mac.strip())


class ChannelReplayGuard:
    """Bounded TTL cache preventing duplicate bot replies when platforms retry webhooks."""

    def __init__(self, max_entries: int = 2000, ttl_seconds: int = 600) -> None:
        self._lock = threading.Lock()
        self._seen: OrderedDict[str, float] = OrderedDict()
        self._max_entries = max_entries
        self._ttl_seconds = ttl_seconds

    def is_duplicate_and_record(self, channel: str, event_id: str, *, now: float | None = None) -> bool:
        if not event_id:
            return False
        ts = time.time() if now is None else now
        key = f"{channel}:{event_id}"
        with self._lock:
            # Prune expired entries from oldest end
            cutoff = ts - self._ttl_seconds
            while self._seen:
                oldest_k, oldest_ts = next(iter(self._seen.items()))
                if oldest_ts < cutoff:
                    self._seen.popitem(last=False)
                else:
                    break
            if key in self._seen:
                return True
            if len(self._seen) >= self._max_entries:
                self._seen.popitem(last=False)
            self._seen[key] = ts
            return False


channel_replay_guard = ChannelReplayGuard()


def extract_channel_event_id(channel: str, payload: dict[str, Any]) -> str:
    """Extract platform-native unique message/event ID for webhook deduplication."""
    ch = channel.strip().lower()
    if ch == "slack":
        return str(payload.get("event_id") or (payload.get("event") or {}).get("client_msg_id") or "").strip()
    if ch == "telegram":
        return str(payload.get("update_id") or (payload.get("message") or {}).get("message_id") or "").strip()
    if ch == "zalo":
        return str((payload.get("message") or {}).get("msg_id") or payload.get("event_id") or "").strip()
    if ch == "teams":
        return str(payload.get("id") or "").strip()
    return ""


def parse_channel_message(channel: str, payload: dict[str, Any]) -> tuple[str, str]:
    """Extract (sender_id, question_text) from Slack, Teams, Telegram, or Zalo OA payloads."""
    ch = channel.strip().lower()
    if ch == "slack":
        ev = payload.get("event") if isinstance(payload.get("event"), dict) else payload
        return str(ev.get("user", "slack-user")), str(ev.get("text", "")).strip()
    if ch == "teams":
        frm = payload.get("from") if isinstance(payload.get("from"), dict) else {}
        return str(frm.get("id", "teams-user")), str(payload.get("text", "")).strip()
    if ch == "telegram":
        msg = payload.get("message") if isinstance(payload.get("message"), dict) else payload
        frm = msg.get("from") if isinstance(msg.get("from"), dict) else {}
        return str(frm.get("id", "telegram-user")), str(msg.get("text", "")).strip()
    if ch == "zalo":
        sender = payload.get("sender") if isinstance(payload.get("sender"), dict) else {}
        msg = payload.get("message") if isinstance(payload.get("message"), dict) else {}
        return str(sender.get("id", "zalo-user")), str(msg.get("text", "")).strip()
    raise ValueError(f"Unsupported channel '{channel}'. Supported: {', '.join(SUPPORTED_CHANNELS)}")


def _truncate_for_channel(channel: str, text: str) -> str:
    limit = CHANNEL_MAX_CHARS.get(channel, 3000)
    if len(text) <= limit:
        return text
    return text[: limit - 16].rstrip() + "\n...(đã rút gọn)"


def format_channel_reply(channel: str, result: EvidenceFirstResult) -> dict[str, Any]:
    """Format an evidence-verified RAG result for the target messaging platform within size limits."""
    ch = channel.strip().lower()
    citations = [
        f"- [{c.source_location or c.source_file}] \"{c.quote[:120]}\""
        for c in result.verified_claims[:3]
    ]
    cite_block = ("\n\nNguồn kiểm chứng:\n" + "\n".join(citations)) if citations else ""
    full_text = _truncate_for_channel(ch, f"{result.answer}{cite_block}")

    if ch == "slack":
        return {"response_type": "ephemeral", "text": full_text}
    if ch == "teams":
        return {"type": "message", "text": full_text}
    if ch == "telegram":
        return {"method": "sendMessage", "text": full_text}
    if ch == "zalo":
        return {"message": {"text": full_text}}
    return {"text": full_text}


def build_teams_hitl_adaptive_card(
    *,
    run_id: str,
    title: str,
    summary: str,
    entra_object_id: str,
    etag: str,
    citations: list[str] | None = None,
) -> dict[str, Any]:
    """Build Azure Bot Framework / Teams Workflows Adaptive Card v1.5 (replaces deprecated O365 Incoming Webhooks May 2026)."""
    cite_text = "\n".join(f"• {c}" for c in (citations or [])[:3]) or "Không có trích dẫn bổ sung."
    return {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "content": {
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "type": "AdaptiveCard",
                    "version": "1.5",
                    "body": [
                        {"type": "TextBlock", "size": "Medium", "weight": "Bolder", "text": title},
                        {"type": "TextBlock", "wrap": True, "text": summary},
                        {"type": "TextBlock", "wrap": True, "isSubtle": True, "text": f"Nguồn kiểm chứng:\n{cite_text}"},
                    ],
                    "actions": [
                        {
                            "type": "Action.Submit",
                            "title": "Phê duyệt (Approve)",
                            "style": "positive",
                            "data": {"run_id": run_id, "decision": "approve", "if_match": etag, "entra_oid": entra_object_id},
                        },
                        {
                            "type": "Action.Submit",
                            "title": "Chỉnh sửa (Edit)",
                            "data": {"run_id": run_id, "decision": "edit", "if_match": etag, "entra_oid": entra_object_id},
                        },
                        {
                            "type": "Action.Submit",
                            "title": "Từ chối (Reject)",
                            "style": "destructive",
                            "data": {"run_id": run_id, "decision": "reject", "if_match": etag, "entra_oid": entra_object_id},
                        },
                    ],
                },
            }
        ],
    }


def build_zalo_zns_approval_payload(
    *,
    phone_masked: str,
    template_id: str,
    run_id: str,
    action_title: str,
    status_label: str,
) -> dict[str, Any]:
    """Build Zalo Notification Service (ZNS) template payload for mobile HITL approval notifications."""
    return {
        "phone": phone_masked,
        "template_id": template_id,
        "template_data": {
            "run_id": run_id,
            "action_title": action_title[:100],
            "status": status_label,
        },
        "tracking_id": f"zns-{run_id[:16]}",
    }
