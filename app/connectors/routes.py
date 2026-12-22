"""FastAPI router for enterprise Data Connectors & ACL synchronization."""

from dataclasses import asdict
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.connectors import (
    SUPPORTED_CONNECTORS,
    ExternalDocumentItem,
    get_connector,
    sync_external_documents,
)
from app.core.exceptions import AuthorizationError
from app.core.security import AuthenticatedUser
from app.db.session import get_session_factory
from app.core.config import settings
from app.rag.service import resolve_request_user

router = APIRouter(prefix="/api/v1/connectors", tags=["Data Connectors"])


class InlineConnectorDocumentSchema(BaseModel):
    external_id: str = Field(..., min_length=1, max_length=256)
    title: str = Field(..., min_length=1, max_length=255)
    content: str = Field(..., min_length=1)
    acl_emails: list[str] = Field(default_factory=list)
    acl_roles: list[str] = Field(default_factory=list)
    department: str | None = None
    classification: str = Field(default="internal", pattern="^(public|internal|confidential|restricted)$")


class ConnectorSyncRequest(BaseModel):
    provider: str = Field(..., pattern="^(google_drive|sharepoint|notion|confluence|github)$")
    access_token: str | None = Field(default=None, description="OAuth/API token for live remote sync")
    source_config: dict[str, str] = Field(default_factory=dict)
    inline_items: list[InlineConnectorDocumentSchema] = Field(
        default_factory=list,
        description="Optional pre-fetched items for testing or webhook-pushed sync",
    )
    persist_to_db: bool = False


@router.get("/supported", summary="List supported enterprise data connectors")
def list_supported_connectors() -> dict[str, object]:
    return {"connectors": list(SUPPORTED_CONNECTORS)}


@router.post("/sync", summary="Synchronize documents and source ACLs into the knowledge base")
def sync_connector_endpoint(
    payload: ConnectorSyncRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    if user.role not in {"admin", "org_admin", "super_admin", "manager", "department_manager"}:
        raise AuthorizationError("Only admins or managers can trigger connector synchronization.")

    if payload.inline_items:
        items = [
            ExternalDocumentItem(
                external_id=i.external_id,
                source_provider=payload.provider,
                title=i.title,
                content=i.content,
                acl_emails=tuple(i.acl_emails),
                acl_roles=tuple(i.acl_roles),
                department=i.department,
                classification=i.classification,
            )
            for i in payload.inline_items
        ]
    else:
        connector = get_connector(payload.provider)
        items = connector.fetch_documents(
            access_token=payload.access_token or "",
            source_config=payload.source_config,
        )

    if payload.persist_to_db and settings.database_url:
        SessionLocal = get_session_factory()
        with SessionLocal() as session:
            report = sync_external_documents(
                provider=payload.provider,
                tenant_id=user.tenant_id,
                items=items,
                session=session,
            )
            return asdict(report)

    report = sync_external_documents(
        provider=payload.provider,
        tenant_id=user.tenant_id,
        items=items,
        session=None,
    )
    return asdict(report)
