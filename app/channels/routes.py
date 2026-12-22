"""FastAPI router for Multi-Channel Bot Webhooks (Slack, Teams, Telegram, Zalo OA)."""

from fastapi import APIRouter, Depends, Header, Request

from app.ai.ollama_client import LLMProvider
from app.channels import SUPPORTED_CHANNELS, format_channel_reply, parse_channel_message, verify_hmac_sha256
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
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
    llm: LLMProvider = Depends(get_llm),
) -> dict[str, object]:
    ch = channel.strip().lower()
    if ch not in SUPPORTED_CHANNELS:
        raise DocumentReadError(f"Unsupported channel '{channel}'.")

    raw_body = await request.body()
    if x_slack_signature and x_webhook_secret:
        if not verify_hmac_sha256(x_webhook_secret, raw_body, x_slack_signature, prefix="v0="):
            raise AuthenticationError("Invalid Slack webhook signature.")

    payload = await request.json()
    if ch == "slack" and payload.get("type") == "url_verification":
        return {"challenge": payload.get("challenge", "")}

    _sender_id, question = parse_channel_message(ch, payload)
    if not question:
        raise DocumentReadError("Incoming channel message contains no text question.")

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
