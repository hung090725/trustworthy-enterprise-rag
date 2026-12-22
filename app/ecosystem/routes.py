"""FastAPI router for Outbound Webhooks and Department Skill Marketplace."""

from dataclasses import asdict
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.core.exceptions import AuthorizationError
from app.core.security import AuthenticatedUser
from app.ecosystem import DEPARTMENT_SKILLS, SUPPORTED_WEBHOOK_EVENTS, outbound_webhook_manager
from app.rag.service import resolve_request_user

router = APIRouter(prefix="/api/v1/ecosystem", tags=["Integration Ecosystem"])


class WebhookCreateRequest(BaseModel):
    target_url: str = Field(..., min_length=8, max_length=500)
    event_types: list[str] = Field(..., min_length=1)
    secret: str = Field(..., min_length=12, max_length=256)


@router.get("/skills", summary="List Department Skill & Workflow Marketplace templates")
def list_department_skills() -> dict[str, object]:
    return {"skills": list(DEPARTMENT_SKILLS)}


@router.get("/webhooks/events", summary="List supported outbound webhook event types")
def list_webhook_events() -> dict[str, object]:
    return {"events": list(SUPPORTED_WEBHOOK_EVENTS)}


@router.post("/webhooks", summary="Register a tenant-scoped HMAC-signed outbound webhook")
def register_outbound_webhook(
    payload: WebhookCreateRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    if user.role not in {"admin", "org_admin", "super_admin"}:
        raise AuthorizationError("Only admins can register outbound webhooks.")
    sub = outbound_webhook_manager.register(
        tenant_id=user.tenant_id,
        target_url=payload.target_url,
        event_types=payload.event_types,
        secret=payload.secret,
    )
    d = asdict(sub)
    d.pop("secret", None)
    return d


@router.get("/webhooks", summary="List registered outbound webhooks for active tenant")
def list_outbound_webhooks(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return {"tenant_id": user.tenant_id, "items": outbound_webhook_manager.list_for_tenant(user.tenant_id)}
