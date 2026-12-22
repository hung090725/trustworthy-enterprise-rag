"""FastAPI router exposing the Zero-Trust Enterprise MCP Server endpoint."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.ai.ollama_client import LLMProvider
from app.core.config import settings
from app.core.exceptions import AuthenticationError
from app.core.security import AuthenticatedUser
from app.mcp.security import MCP_TOOL_TIERS
from app.mcp.server import (
    MCP_PROTOCOL_VERSION,
    get_mcp_tools_with_security_metadata,
    handle_mcp_jsonrpc,
    mcp_integrity_registry,
)
from app.rag.service import get_corpus, get_llm, resolve_request_user
from app.retrieval.hybrid import EvidenceCandidate

router = APIRouter(prefix="/api/v1/mcp", tags=["Enterprise MCP Server"])


class ExternalToolScanRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="")
    inputSchema: dict[str, Any] = Field(default_factory=dict)
    pinned_hash: str | None = Field(default=None)


@router.get("/manifest", summary="Return MCP server capabilities, governance tiers, and SHA-256 tool pins")
def mcp_manifest_endpoint() -> dict[str, object]:
    return {
        "name": "trustworthy-enterprise-rag-mcp",
        "protocolVersion": MCP_PROTOCOL_VERSION,
        "auth_required_in_production": True,
        "security_controls": {
            "governance_tiers": dict(MCP_TOOL_TIERS),
            "sha256_rug_pull_pinning": True,
            "tool_poisoning_scanner": True,
            "strict_tenant_binding": True,
        },
        "tools": get_mcp_tools_with_security_metadata(),
    }


@router.get("/security/policy", summary="Inspect Zero-Trust MCP governance tiers and pinned SHA-256 manifest hashes")
def mcp_security_policy_endpoint(
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return {
        "protocolVersion": MCP_PROTOCOL_VERSION,
        "governance_matrix": dict(MCP_TOOL_TIERS),
        "pinned_tool_hashes": mcp_integrity_registry.pinned_hashes,
        "mandatory_auth_active": bool(settings.auth_enabled or settings.app_env == "production"),
    }


@router.post("/security/scan-tool", summary="Audit an external MCP tool descriptor for Tool Poisoning and Rug-Pull drift")
def mcp_scan_external_tool_endpoint(
    payload: ExternalToolScanRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, Any]:
    return mcp_integrity_registry.audit_external_tool_definition(
        {
            "name": payload.name,
            "description": payload.description,
            "inputSchema": payload.inputSchema,
        },
        pinned_hash=payload.pinned_hash,
    )


@router.post("", summary="Handle MCP JSON-RPC 2.0 requests under Mandatory Auth, Allow/Ask/Deny & SHA-256 Pinning")
def mcp_jsonrpc_endpoint(
    payload: dict[str, Any],
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
    llm: LLMProvider = Depends(get_llm),
) -> dict[str, Any]:
    if (settings.auth_enabled or settings.app_env == "production") and user.user_id.startswith("demo-"):
        raise AuthenticationError("MCP endpoint requires verified JWT or X-API-Key authentication.")
    return handle_mcp_jsonrpc(payload, user=user, corpus=corpus, llm=llm)
