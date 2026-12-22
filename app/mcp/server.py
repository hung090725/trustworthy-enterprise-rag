"""Enterprise MCP Server (JSON-RPC 2.0) enforcing JWT/X-API-Key, RBAC, and Evidence Verification."""

from __future__ import annotations

from typing import Any

from app.ai.ollama_client import LLMProvider
from app.core.security import AuthenticatedUser
from app.rag.service import ask_question
from app.rag.workflows import run_compliance_audit
from app.retrieval.graph_rag import knowledge_graph_store
from app.retrieval.hybrid import EvidenceCandidate

MCP_PROTOCOL_VERSION = "2025-03-26"

MCP_TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": "search_enterprise_knowledge",
        "description": "Ask enterprise documents with RBAC/tenant isolation and verbatim citation verification.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "top_k": {"type": "integer", "default": 3},
                "use_db": {"type": "boolean", "default": False},
            },
            "required": ["question"],
        },
    },
    {
        "name": "query_knowledge_graph",
        "description": "Traverse tenant-scoped Policy -> Department -> Process Knowledge Graph.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "max_hops": {"type": "integer", "default": 3},
            },
            "required": ["query"],
        },
    },
    {
        "name": "run_compliance_audit",
        "description": "Audit draft policy clauses against authorized enterprise rules.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "draft_text": {"type": "string"},
                "top_k": {"type": "integer", "default": 3},
            },
            "required": ["draft_text"],
        },
    },
)


def handle_mcp_jsonrpc(
    payload: dict[str, Any],
    *,
    user: AuthenticatedUser,
    corpus: tuple[EvidenceCandidate, ...],
    llm: LLMProvider,
) -> dict[str, Any]:
    """Dispatch a standard MCP JSON-RPC 2.0 request under strict caller permissions."""
    req_id = payload.get("id")
    method = str(payload.get("method", ""))
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "serverInfo": {"name": "trustworthy-enterprise-rag-mcp", "version": "1.0.0"},
                "capabilities": {"tools": {"listChanged": False}},
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": list(MCP_TOOLS)}}

    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}

        if tool_name == "search_enterprise_knowledge":
            q = str(args.get("question", "")).strip()
            if not q:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": "question is required"}}
            res, _hits, _src = ask_question(
                question=q,
                top_k=int(args.get("top_k", 3)),
                user=user,
                corpus=corpus,
                llm=llm,
                use_db=bool(args.get("use_db", False)),
                use_cache=True,
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": res.answer}],
                    "structuredContent": {
                        "status": res.status,
                        "verification_ratio": res.verification_ratio,
                        "citations": [c.source_location or c.source_file for c in res.verified_claims],
                    },
                },
            }

        if tool_name == "query_knowledge_graph":
            q = str(args.get("query", "")).strip()
            out = knowledge_graph_store.traverse_impact(
                tenant_id=user.tenant_id,
                start_query=q,
                max_hops=int(args.get("max_hops", 3)),
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "json", "json": out}], "structuredContent": out},
            }

        if tool_name == "run_compliance_audit":
            draft = str(args.get("draft_text", "")).strip()
            out = run_compliance_audit(
                draft_text=draft,
                user=user,
                candidates=corpus,
                top_k=int(args.get("top_k", 3)),
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "json", "json": out}], "structuredContent": out},
            }

        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"}}

    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unsupported method: {method}"}}
