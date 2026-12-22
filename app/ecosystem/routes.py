"""FastAPI router for Outbound Webhooks, Delivery Audit Ledger, and Department Skill Marketplace."""

from dataclasses import asdict
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.exceptions import AuthorizationError
from app.core.security import AuthenticatedUser
from app.ecosystem import DEPARTMENT_SKILLS, SUPPORTED_WEBHOOK_EVENTS, outbound_webhook_manager
from app.rag.service import resolve_request_user

router = APIRouter(prefix="/api/v1/ecosystem", tags=["Integration Ecosystem"])

_ADMIN_ROLES = frozenset({"admin", "org_admin", "tenant_admin", "super_admin"})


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


@router.post("/webhooks", summary="Register a tenant-scoped SSRF-validated HMAC-signed outbound webhook")
def register_outbound_webhook(
    payload: WebhookCreateRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    if user.role not in _ADMIN_ROLES:
        raise AuthorizationError("Only admins can register outbound webhooks.")
    try:
        sub = outbound_webhook_manager.register(
            tenant_id=user.tenant_id,
            target_url=payload.target_url,
            event_types=payload.event_types,
            secret=payload.secret,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    d = asdict(sub)
    d.pop("secret", None)
    return d


@router.get("/webhooks", summary="List registered outbound webhooks for active tenant")
def list_outbound_webhooks(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return {"tenant_id": user.tenant_id, "items": outbound_webhook_manager.list_for_tenant(user.tenant_id)}


@router.delete("/webhooks/{webhook_id}", summary="Delete an outbound webhook for active tenant")
def delete_outbound_webhook(
    webhook_id: str,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    if user.role not in _ADMIN_ROLES:
        raise AuthorizationError("Only admins can delete outbound webhooks.")
    removed = outbound_webhook_manager.unregister(tenant_id=user.tenant_id, webhook_id=webhook_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Webhook subscription not found.")
    return {"deleted": True, "webhook_id": webhook_id}


@router.get("/webhooks/deliveries", summary="List recent outbound webhook delivery attempts for active tenant")
def list_webhook_deliveries(
    limit: int = 50,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return {
        "tenant_id": user.tenant_id,
        "deliveries": outbound_webhook_manager.list_deliveries(user.tenant_id, limit=max(1, min(limit, 200))),
    }
