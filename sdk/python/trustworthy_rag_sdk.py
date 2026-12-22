"""Official Python SDK for Trustworthy Enterprise RAG Platform."""

from __future__ import annotations

from typing import Any
import httpx


class TrustworthyRagClient:
    """Lightweight Python client for Enterprise RAG, Workflows, and MCP tools."""

    def __init__(self, base_url: str, *, api_key: str | None = None, bearer_token: str | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self._headers: dict[str, str] = {"Content-Type": "application/json"}
        if api_key:
            self._headers["X-API-Key"] = api_key
        if bearer_token:
            self._headers["Authorization"] = f"Bearer {bearer_token}"
        self._client = httpx.Client(timeout=30.0, trust_env=False)

    def ask(self, question: str, *, top_k: int = 3, use_db: bool = False) -> dict[str, Any]:
        resp = self._client.post(
            f"{self.base_url}/api/v1/rag/ask",
            headers=self._headers,
            json={"question": question, "top_k": top_k, "use_db": use_db},
        )
        resp.raise_for_status()
        return resp.json()

    def mcp_call(self, tool_name: str, arguments: dict[str, Any], *, req_id: int = 1) -> dict[str, Any]:
        resp = self._client.post(
            f"{self.base_url}/api/v1/mcp",
            headers=self._headers,
            json={"jsonrpc": "2.0", "id": req_id, "method": "tools/call", "params": {"name": tool_name, "arguments": arguments}},
        )
        resp.raise_for_status()
        return resp.json()
