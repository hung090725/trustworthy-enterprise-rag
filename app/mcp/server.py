"""Enterprise MCP Server (JSON-RPC 2.0) enforcing Zero-Trust Auth, Allow/Ask/Deny, SHA-256 Rug-Pull Pinning & Tool Poisoning Guard."""

from __future__ import annotations

from typing import Any

from app.ai.ollama_client import LLMProvider
from app.core.audit_chain import tamper_evident_audit_chain
from app.core.security import AuthenticatedUser
from app.mcp.security import (
    MCP_TOOL_TIERS,
    McpIntegrityRegistry,
    evaluate_mcp_tool_policy,
)
from app.rag.service import ask_question
from app.rag.workflows import hitl_action_store, run_compliance_audit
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
    {
        "name": "draft_verified_action",
        "description": "Create a Human-in-the-Loop (HITL) enterprise action draft (leave_request or it_helpdesk_ticket) requiring explicit human approval before execution.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action_type": {"type": "string", "enum": ["leave_request", "it_helpdesk_ticket"]},
                "title": {"type": "string"},
                "payload": {"type": "object"},
            },
            "required": ["action_type", "title"],
        },
    },
)

mcp_integrity_registry = McpIntegrityRegistry(MCP_TOOLS)


def get_mcp_tools_with_security_metadata() -> list[dict[str, Any]]:
    """Return MCP tool definitions annotated with Zero-Trust governance tier and SHA-256 manifest pin."""
    enriched: list[dict[str, Any]] = []
    pinned = mcp_integrity_registry.pinned_hashes
    for tool in MCP_TOOLS:
        name = str(tool["name"])
        enriched.append(
            {
                **tool,
                "x-security-tier": MCP_TOOL_TIERS.get(name, "deny"),
                "x-sha256-pin": pinned.get(name, ""),
            }
        )
    return enriched


def handle_mcp_jsonrpc(
    payload: dict[str, Any],
    *,
    user: AuthenticatedUser,
    corpus: tuple[EvidenceCandidate, ...],
    llm: LLMProvider,
) -> dict[str, Any]:
    """Dispatch a standard MCP JSON-RPC 2.0 request under Zero-Trust governance and caller permissions."""
    req_id = payload.get("id")
    method = str(payload.get("method", ""))
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "serverInfo": {"name": "trustworthy-enterprise-rag-mcp", "version": "1.1.0"},
                "capabilities": {"tools": {"listChanged": False}},
                "security": {
                    "governance": "allow_ask_deny",
                    "rugPullPinning": "sha256",
                    "toolPoisoningGuard": True,
                    "tenantIsolationBinding": True,
                },
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": get_mcp_tools_with_security_metadata()}}

    if method == "tools/call":
        tool_name = str(params.get("name", ""))
        args = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}

        # 1. Verify runtime SHA-256 tool manifest integrity (Rug-Pull Guard)
        tool_def = next((t for t in MCP_TOOLS if t["name"] == tool_name), None)
        if tool_def is not None:
            is_valid, expected_h, actual_h = mcp_integrity_registry.verify_tool_integrity(tool_def)
            if not is_valid:
                tamper_evident_audit_chain.append(
                    tenant_id=user.tenant_id,
                    actor_id=user.user_id,
                    action="mcp_rug_pull_blocked",
                    outcome="blocked",
                    details={"tool": tool_name, "expected_sha256": expected_h, "actual_sha256": actual_h},
                )
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {
                        "code": -32003,
                        "message": f"Tool integrity violation (Rug-Pull detected) for '{tool_name}'.",
                    },
                }

        # 2. Enforce Allow/Ask/Deny policy, Tool Poisoning scan & Cross-Tenant Binding
        decision = evaluate_mcp_tool_policy(tool_name=tool_name, user=user, arguments=args)
        if decision.tier == "deny":
            tamper_evident_audit_chain.append(
                tenant_id=user.tenant_id,
                actor_id=user.user_id,
                action="mcp_tool_denied",
                outcome="denied",
                details={"tool": tool_name, "reason": decision.reason, "signals": list(decision.signals)},
            )
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32002 if decision.signals else -32601,
                    "message": decision.reason,
                    "data": {"tier": "deny", "signals": list(decision.signals)},
                },
            }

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
                        "security_tier": "allow",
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

        if tool_name == "draft_verified_action":
            action_type = str(args.get("action_type", "")).strip()
            title = str(args.get("title", "")).strip()
            action_payload = args.get("payload") if isinstance(args.get("payload"), dict) else {}
            if not action_type or not title:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": "action_type and title are required"},
                }
            try:
                record = hitl_action_store.create_draft(
                    user=user,
                    action_type=action_type,
                    title=title,
                    payload=action_payload,
                )
            except ValueError as exc:
                return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32602, "message": str(exc)}}

            tamper_evident_audit_chain.append(
                tenant_id=user.tenant_id,
                actor_id=user.user_id,
                action="mcp_hitl_draft_created",
                outcome="pending_approval",
                details={"tool": tool_name, "action_id": record.action_id, "action_type": record.action_type},
            )
            out = {
                "security_tier": "ask",
                "requires_human_approval": True,
                "action_id": record.action_id,
                "status": record.status,
                "approval_endpoint": f"/api/v1/rag/workflows/actions/{record.action_id}/confirm",
                "message": "Bản nháp tác vụ đã được tạo. Bắt buộc con người phê duyệt trước khi thực thi.",
            }
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "json", "json": out}], "structuredContent": out},
            }

        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"}}

    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unsupported method: {method}"}}
