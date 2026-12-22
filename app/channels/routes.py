"""FastAPI router for Multi-Channel Bot Webhooks (Slack, Teams, Telegram, Zalo OA)."""

from fastapi import APIRouter, Depends, Header, Request

from app.ai.ollama_client import LLMProvider
from app.channels import (
    SUPPORTED_CHANNELS,
    channel_replay_guard,
    extract_channel_event_id,
    format_channel_reply,
    parse_channel_message,
    verify_hmac_sha256,
    verify_slack_v0_signature,
    verify_telegram_secret_token,
)
from app.core.exceptions import AuthenticationError, DocumentReadError
from app.core.security import AuthenticatedUser
from app.rag.service import ask_question, get_corpus, get_llm, resolve_request_user
from app.retrieval.hybrid import EvidenceCandidate

router = APIRouter(prefix="/api/v1/channels", tags=["Multi-Channel Delivery"])


@router.get("/supported", summary="List supported enterprise messaging channels")
def list_supported_channels() -> dict[str, object]:
    return {"channels": list(SUPPORTED_CHANNELS)}


@router.post("/{channel}/webhook", summary="Receive Slack/Teams/Telegram/Zalo message and reply with verified RAG")
async def channel_webhook_endpoint(
    channel: str,
    request: Request,
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
    x_slack_signature: str | None = Header(default=None, alias="X-Slack-Signature"),
    x_slack_timestamp: str | None = Header(default=None, alias="X-Slack-Request-Timestamp"),
    x_telegram_secret: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
    llm: LLMProvider = Depends(get_llm),
) -> dict[str, object]:
    ch = channel.strip().lower()
    if ch not in SUPPORTED_CHANNELS:
        raise DocumentReadError(f"Unsupported channel '{channel}'.")

    raw_body = await request.body()
    if x_slack_signature and x_webhook_secret:
        if x_slack_timestamp:
            if not verify_slack_v0_signature(x_webhook_secret, x_slack_timestamp, raw_body, x_slack_signature):
                raise AuthenticationError("Invalid or expired Slack v0 webhook signature.")
        elif not verify_hmac_sha256(x_webhook_secret, raw_body, x_slack_signature, prefix="v0="):
            raise AuthenticationError("Invalid Slack webhook signature.")

    if ch == "telegram" and x_telegram_secret and x_webhook_secret:
        if not verify_telegram_secret_token(x_webhook_secret, x_telegram_secret):
            raise AuthenticationError("Invalid Telegram webhook secret token.")

    payload = await request.json()
    if ch == "slack" and payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge", "")}

    event_id = extract_channel_event_id(ch, payload)
    if event_id and channel_replay_guard.is_duplicate_and_record(ch, event_id):
        return {"status": "duplicate_ignored", "channel": ch, "event_id": event_id}

    _sender_id, question = parse_channel_message(ch, payload)
    if not question:
        raise DocumentReadError("Incoming channel message contains no text question.")

    # Gói 1 Zalo OA Quick-Capture: allow household businesses to record sales/purchase receipts directly via Zalo
    if ch == "zalo":
        q_low = question.lower()
        if any(k in q_low for k in ("ghi hóa đơn", "ghi hoa don", "bán ", "ban ", "mua ", "phiếu bán", "phieu ban")):
            from app.solutions.household_tax import household_ledger_store, parse_invoice_from_text

            entry = parse_invoice_from_text(question, tenant_id=user.tenant_id, source_channel="zalo_oa")
            if entry.total_amount_vnd > 0:
                household_ledger_store.add_entry(entry)
                summary = household_ledger_store.summarize(user.tenant_id)
                first_dl = summary["deadlines"][0]
                reply = (
                    f"✅ Đã ghi sổ {'Bán hàng' if entry.entry_type == 'ban_hang' else 'Mua hàng'} ({entry.invoice_no}):\n"
                    f"• Mặt hàng: {entry.item_name}\n"
                    f"• Ngày: {entry.invoice_date} | Số tiền: {entry.total_amount_vnd:,} VNĐ\n"
                    f"• Doanh thu lũy kế 2026: {summary['total_revenue_vnd']:,} VNĐ "
                    f"({summary['e_invoice_threshold_percent']}% ngưỡng 1 tỷ HĐĐT NĐ 70/2025)\n"
                    f"⏰ Nhắc lịch: {first_dl['title']} — còn {first_dl['days_remaining']} ngày (hạn {first_dl['due_date']})."
                )
                return {"message": {"text": reply}, "recorded_entry": entry.to_dict()}

    result, _hits, _src = ask_question(
        question=question,
        top_k=3,
        user=user,
        corpus=corpus,
        llm=llm,
        use_db=False,
        use_cache=True,
    )
    return format_channel_reply(ch, result)
