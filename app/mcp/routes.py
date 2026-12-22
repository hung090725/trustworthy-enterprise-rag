"""FastAPI router exposing the Enterprise MCP Server endpoint."""

from typing import Any

from fastapi import APIRouter, Depends

from app.ai.ollama_client import LLMProvider
from app.core.security import AuthenticatedUser
from app.mcp.server import MCP_PROTOCOL_VERSION, MCP_TOOLS, handle_mcp_jsonrpc
from app.rag.service import get_corpus, get_llm, resolve_request_user
from app.retrieval.hybrid import EvidenceCandidate

router = APIRouter(prefix="/api/v1/mcp", tags=["Enterprise MCP Server"])


@router.get("/manifest", summary="Return MCP server capabilities and tool schemas")
def mcp_manifest_endpoint() -> dict[str, object]:
    return {
        "name": "trustworthy-enterprise-rag-mcp",
        "protocolVersion": MCP_PROTOCOL_VERSION,
        "tools": list(MCP_TOOLS),
    }


@router.post("", summary="Handle MCP JSON-RPC 2.0 requests under JWT / X-API-Key & RBAC")
def mcp_jsonrpc_endpoint(
    payload: dict[str, Any],
    user: AuthenticatedUser = Depends(resolve_request_user),
    corpus: tuple[EvidenceCandidate, ...] = Depends(get_corpus),
    llm: LLMProvider = Depends(get_llm),
) -> dict[str, Any]:
    return handle_mcp_jsonrpc(payload, user=user, corpus=corpus, llm=llm)
