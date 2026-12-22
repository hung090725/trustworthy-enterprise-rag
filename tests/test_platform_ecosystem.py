"""Tests for Platform Ecosystem: MCP Server, Visual Citation Preview, Document Studio, Webhooks, Skills, SDK."""

import json

from fastapi.testclient import TestClient

from app.ecosystem import OutboundWebhookManager
from app.rag.routes import get_llm
from main import app
from sdk.python.trustworthy_rag_sdk import TrustworthyRagClient


class _McpStubLLM:
    llm_model = "mcp-stub"

    def generate(self, prompt: str, *, system: str = "", temperature: float = 0.1, json_mode: bool = False) -> str:
        ev_id = "02_chinh_sach_nghi_phep.txt#chunk-0"
        quote = "12 ngày"
        if "[EVIDENCE_ID=" in prompt:
            block = prompt.split("[EVIDENCE_ID=", 1)[1]
            ev_id = block.split(" ", 1)[0].strip()
            lines = [ln.strip() for ln in block.splitlines()[1:] if ln.strip() and not ln.strip().startswith("<")]
            for ln in lines:
                if "12" in ln:
                    quote = ln[:120]
                    break
            else:
                if lines:
                    quote = lines[0][:120]
        return json.dumps(
            {
                "claims": [
                    {
                        "statement": "Nhân viên chính thức được hưởng 12 ngày nghỉ phép năm.",
                        "evidence_id": ev_id,
                        "quote": quote,
                    }
                ]
            },
            ensure_ascii=False,
        )


def test_mcp_server_manifest_and_jsonrpc_tools():
    client = TestClient(app)

    m_res = client.get("/api/v1/mcp/manifest")
    assert m_res.status_code == 200
    assert any(t["name"] == "search_enterprise_knowledge" for t in m_res.json()["tools"])

    init_res = client.post("/api/v1/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_res.status_code == 200
    assert init_res.json()["result"]["serverInfo"]["name"] == "trustworthy-enterprise-rag-mcp"

    app.dependency_overrides[get_llm] = lambda: _McpStubLLM()
    try:
        call_res = client.post(
            "/api/v1/mcp",
            headers={"X-Demo-Role": "employee"},
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "search_enterprise_knowledge",
                    "arguments": {"question": "Nhân viên chính thức được nghỉ phép mấy ngày?", "top_k": 3},
                },
            },
        )
        assert call_res.status_code == 200
        assert call_res.json()["result"]["structuredContent"]["status"] == "verified"
    finally:
        app.dependency_overrides.clear()


def test_visual_citation_preview_and_verified_document_studio():
    client = TestClient(app)

    prev_res = client.get(
        "/api/v1/rag/citations/preview",
        headers={"X-Demo-Role": "employee"},
        params={"source_file": "02_chinh_sach_nghi_phep.txt", "chunk_index": 0, "quote": "nghỉ phép"},
    )
    assert prev_res.status_code == 200
    assert prev_res.json()["highlight_start"] is not None

    md_rep = client.post(
        "/api/v1/studio/generate-report",
        headers={"X-Demo-Role": "employee"},
        json={"title": "Báo cáo Chính sách Nghỉ phép", "topic": "nghỉ phép", "format": "markdown"},
    )
    assert md_rep.status_code == 200
    assert "## Mục lục" in md_rep.json()["markdown"]

    docx_rep = client.post(
        "/api/v1/studio/generate-report",
        headers={"X-Demo-Role": "employee"},
        json={"title": "Báo cáo DOCX", "topic": "nghỉ phép", "format": "docx"},
    )
    assert docx_rep.status_code == 200
    assert docx_rep.content[:2] == b"PK"

    xlsx_diff = client.post(
        "/api/v1/studio/export-comparison-xlsx",
        headers={"X-Demo-Role": "employee"},
        json={
            "old_label": "2026",
            "new_label": "2027",
            "old_text": "Nghỉ phép 12 ngày.",
            "new_text": "Nghỉ phép 15 ngày.",
        },
    )
    assert xlsx_diff.status_code == 200
    assert xlsx_diff.content[:2] == b"PK"

    quiz_res = client.post(
        "/api/v1/studio/generate-quiz",
        headers={"X-Demo-Role": "employee"},
        json={"topic": "nghỉ phép", "num_questions": 2},
    )
    assert quiz_res.status_code == 200
    assert quiz_res.json()["total_questions"] >= 1


def test_ecosystem_skills_webhooks_and_python_sdk():
    client = TestClient(app)

    sk_res = client.get("/api/v1/ecosystem/skills")
    assert sk_res.status_code == 200
    assert len(sk_res.json()["skills"]) >= 3

    wh_res = client.post(
        "/api/v1/ecosystem/webhooks",
        headers={"X-Demo-Role": "admin"},
        json={
            "target_url": "https://hooks.enterprise.internal/rag-events",
            "event_types": ["document.indexed", "contradiction.detected"],
            "secret": "webhook-hmac-secret-1234",
        },
    )
    assert wh_res.status_code == 200
    assert "document.indexed" in wh_res.json()["event_types"]

    body, sig = OutboundWebhookManager.sign_payload("sec", {"event": "document.indexed"})
    assert sig.startswith("sha256=") and len(body) > 0

    sdk = TrustworthyRagClient("https://rag.example.internal", api_key="rag_live_demo")
    assert sdk._headers["X-API-Key"] == "rag_live_demo"
