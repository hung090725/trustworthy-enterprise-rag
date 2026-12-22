"""FastAPI router exposing the Zero-Trust Enterprise MCP Server endpoint."""

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.ai.ollama_client import LLMProvider
from app.core.config import settings
from app.core.exceptions import AuthenticationError
from app.core.security import AuthenticatedUser
from app.mcp.security import (
    MCP_EGRESS_ALLOWLIST,
    MCP_OAUTH_POLICY,
    MCP_TOOL_TIERS,
    check_mcp_token_passthrough,
    mcp_siem_alerts,
    validate_egress_target,
    verify_internal_registry_server,
)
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
            "oauth_policy": dict(MCP_OAUTH_POLICY),
            "sha256_rug_pull_pinning": True,
            "tool_poisoning_scanner": True,
            "strict_tenant_binding": True,
            "no_token_passthrough": True,
            "verified_internal_registry_cosign_sbom": True,
            "egress_allowlist": sorted(MCP_EGRESS_ALLOWLIST),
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


@router.post("/security/check-egress", summary="Validate outbound MCP/Agent host against Egress Allowlist & SSRF guard")
def mcp_check_egress_endpoint(
    payload: dict[str, Any],
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    target = str(payload.get("target", ""))
    allowed, reason = validate_egress_target(target)
    return {"target": target, "allowed": allowed, "reason": reason, "allowlist": sorted(MCP_EGRESS_ALLOWLIST)}


@router.post("/security/verify-registry", summary="Verify MCP server supply chain (Cosign + SBOM + Internal Registry)")
def mcp_verify_registry_endpoint(
    payload: dict[str, Any],
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    res = verify_internal_registry_server(
        server_name=str(payload.get("server_name", "unknown")),
        registry_host=str(payload.get("registry_host", "")),
        cosign_signature_verified=bool(payload.get("cosign_signature_verified", False)),
        sbom_digest_sha256=str(payload.get("sbom_digest_sha256", "")),
    )
    if not res["approved"]:
        mcp_siem_alerts.emit(
            tenant_id=user.tenant_id,
            severity="HIGH",
            owasp_category="MCP04_MCP09_SupplyChain",
            tool_name=str(res["server_name"]),
            detail=f"Rejected untrusted MCP server: {res['reasons']}",
        )
    return res


@router.get("/security/siem-alerts", summary="List PII-redacted MCP SIEM alerts with correlation IDs for active tenant")
def mcp_siem_alerts_endpoint(
    limit: int = 50,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return {
        "tenant_id": user.tenant_id,
        "alerts": mcp_siem_alerts.list_for_tenant(user.tenant_id, limit=max(1, min(limit, 200))),
    }


@router.post("", summary="Handle MCP JSON-RPC 2.0 requests under Mandatory Auth, Allow/Ask/Deny, No-Passthrough & SHA-256 Pinning")
def mcp_jsonrpc_endpoint(
    payload: dict[str, Any],
    request: Request,
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
    llm: LLMProvider = Depends(get_llm),
) -> dict[str, Any]:
    ok_pt, pt_reason = check_mcp_token_passthrough(dict(request.headers))
    if not ok_pt:
        raise AuthenticationError(pt_reason or "MCP Token Passthrough is forbidden.")
    if (settings.auth_enabled or settings.app_env == "production") and user.user_id.startswith("demo-"):
        raise AuthenticationError("MCP endpoint requires verified JWT or X-API-Key authentication.")
    return handle_mcp_jsonrpc(payload, user=user, corpus=corpus, llm=llm)
