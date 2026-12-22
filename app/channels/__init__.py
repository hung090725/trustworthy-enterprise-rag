"""Multi-Channel Bot Adapters (Slack, Microsoft Teams, Telegram, Zalo OA) with signature verification."""

from __future__ import annotations

import hashlib
import hmac
from typing import Any

from app.rag.evidence_first import EvidenceFirstResult

SUPPORTED_CHANNELS: tuple[str, ...] = ("slack", "teams", "telegram", "zalo")


def verify_hmac_sha256(secret: str, body: bytes, signature: str, *, prefix: str = "") -> bool:
    """Verify webhook HMAC-SHA256 signature in constant time."""
    if not secret or not signature:
        return False
    expected = prefix + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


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


def format_channel_reply(channel: str, result: EvidenceFirstResult) -> dict[str, Any]:
    """Format an evidence-verified RAG result for the target messaging platform."""
    ch = channel.strip().lower()
    citations = [
        f"- [{c.source_location or c.source_file}] \"{c.quote[:120]}\""
        for c in result.verified_claims[:3]
    ]
    cite_block = ("\n\nNguồn kiểm chứng:\n" + "\n".join(citations)) if citations else ""
    full_text = f"{result.answer}{cite_block}"

    if ch == "slack":
        return {"response_type": "ephemeral", "text": full_text}
    if ch == "teams":
        return {"type": "message", "text": full_text}
    if ch == "telegram":
        return {"method": "sendMessage", "text": full_text}
    if ch == "zalo":
        return {"message": {"text": full_text}}
    return {"text": full_text}
