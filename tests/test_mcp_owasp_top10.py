"""Tests for complete OWASP MCP Top 10 (MCP01-MCP10) Streamable HTTP 2026-07-28+ Controls."""

from __future__ import annotations

from app.mcp.security import (
    MCP_OAUTH_POLICY,
    McpSiemAlertBuffer,
    compute_tool_manifest_hash,
    scrub_and_bound_mcp_output,
    validate_mcp_oauth_client_and_aud,
    verify_internal_registry_server,
)


def test_mcp01_mcp07_oauth21_pkce_strict_aud_and_disabled_dcr():
    assert MCP_OAUTH_POLICY["dynamic_client_registration_enabled"] is False
    assert MCP_OAUTH_POLICY["streamable_http_spec"] == "2026-07-28"

    clients = {"vscode-fpt": ("http://127.0.0.1:4100/callback",)}
    consented = {"vscode-fpt"}

    # DCR must be rejected
    ok_dcr, msg_dcr = validate_mcp_oauth_client_and_aud(
        client_id="evil-dyn",
        redirect_uri="https://evil.example/cb",
        token_audience="trustworthy-rag-api",
        expected_audience="trustworthy-rag-api",
        pkce_challenge="a" * 43,
        is_dynamic_registration=True,
    )
    assert ok_dcr is False and "DCR" in msg_dcr

    # Wrong aud (Confused Deputy) rejected
    ok_aud, _ = validate_mcp_oauth_client_and_aud(
        client_id="vscode-fpt",
        redirect_uri="http://127.0.0.1:4100/callback",
        token_audience="other-api",
        expected_audience="trustworthy-rag-api",
        pkce_challenge="a" * 43,
        registered_clients=clients,
        consented_clients=consented,
    )
    assert ok_aud is False

    # Redirect URI mismatch rejected
    ok_redir, _ = validate_mcp_oauth_client_and_aud(
        client_id="vscode-fpt",
        redirect_uri="http://127.0.0.1:4100/evil-path",
        token_audience="trustworthy-rag-api",
        expected_audience="trustworthy-rag-api",
        pkce_challenge="a" * 43,
        registered_clients=clients,
        consented_clients=consented,
    )
    assert ok_redir is False

    # Valid OAuth 2.1 + PKCE + aud + exact redirect + consent passes
    ok_good, _ = validate_mcp_oauth_client_and_aud(
        client_id="vscode-fpt",
        redirect_uri="http://127.0.0.1:4100/callback",
        token_audience="trustworthy-rag-api",
        expected_audience="trustworthy-rag-api",
        pkce_challenge="a" * 43,
        registered_clients=clients,
        consented_clients=consented,
    )
    assert ok_good is True


def test_mcp03_annotations_pinning_mcp04_cosign_sbom_and_mcp08_mcp10_siem_dlp():
    base_tool = {"name": "search", "description": "Search docs", "inputSchema": {"type": "object"}}
    h1 = compute_tool_manifest_hash({**base_tool, "annotations": {"readOnlyHint": True}})
    h2 = compute_tool_manifest_hash({**base_tool, "annotations": {"readOnlyHint": False}})
    assert h1 != h2

    bad_srv = verify_internal_registry_server(
        server_name="postmark-mcp",
        registry_host="npmjs.org",
        cosign_signature_verified=False,
        sbom_digest_sha256="not-a-sha256",
    )
    assert bad_srv["approved"] is False
    assert len(bad_srv["reasons"]) == 3

    good_srv = verify_internal_registry_server(
        server_name="fpt-rag-mcp",
        registry_host="registry.fpt-software.internal",
        cosign_signature_verified=True,
        sbom_digest_sha256="a" * 64,
    )
    assert good_srv["approved"] is True

    # MCP08 & MCP10: PII redaction + context overflow cap + SIEM alert redaction
    bounded = scrub_and_bound_mcp_output("Key sk-secret1234567890abcd " + ("X" * 500), max_chars=120)
    assert "sk-secret1234567890abcd" not in bounded["text"]
    assert bounded["truncated"] is True

    siem = McpSiemAlertBuffer()
    alert = siem.emit(
        tenant_id="t-fpt",
        severity="critical",
        owasp_category="MCP03_RugPull",
        tool_name="jira_sync",
        detail="Detected Rug-Pull using key sk-leak1234567890abcdef in ODC-JP-01-99",
    )
    assert "sk-leak1234567890abcdef" not in alert.detail
    assert len(siem.list_for_tenant("t-fpt")) == 1
