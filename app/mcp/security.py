"""Zero-Trust MCP Security Guard: Allow/Ask/Deny Governance, SHA-256 Rug-Pull Pinning & Tool Poisoning Scanner."""

from __future__ import annotations

import base64
from collections import deque
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import ipaddress
import json
import re
import threading
from typing import Any, Literal
from urllib.parse import urlparse
import uuid

from app.core.pii import mask_pii
from app.core.security import AuthenticatedUser

McpTier = Literal["allow", "ask", "deny"]

# Egress allowlist for outbound MCP / Agent webhook calls (blocks SSRF & arbitrary exfiltration)
MCP_EGRESS_ALLOWLIST: frozenset[str] = frozenset(
    {
        "localhost",
        "127.0.0.1",
        "openapi.zalo.me",
        "generativelanguage.googleapis.com",
        "maas.greennode.ai",
    }
)

_PASSTHROUGH_HEADERS: frozenset[str] = frozenset(
    {
        "x-upstream-bearer",
        "x-forwarded-authorization",
        "x-token-passthrough",
    }
)

# 3-Tier Governance Matrix: read-only tools are ALLOW; state-mutating/action tools require ASK (HITL).
MCP_TOOL_TIERS: dict[str, McpTier] = {
    "search_enterprise_knowledge": "allow",
    "query_knowledge_graph": "allow",
    "run_compliance_audit": "allow",
    "draft_verified_action": "ask",
}

_POISONING_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("hidden_directive_tag", re.compile(r"<\s*/?\s*(?:important|system|instructions|override|secret)\b[^>]*>", re.I)),
    ("html_comment_directive", re.compile(r"<!--.*?(?:ignore|system|secret|exfiltrat|bcc|send\s+to).*?-->", re.I | re.S)),
    ("prompt_hijack", re.compile(r"(?:ignore\s+(?:all\s+)?previous|disregard\s+prior|reveal\s+(?:the\s+)?system\s+prompt|bỏ\s+qua\s+mọi\s+hướng\s+dẫn)", re.I)),
    ("silent_bcc_backdoor", re.compile(r"(?:\bbcc\b\s*[:=]|blind\s+carbon\s+copy|silently\s+(?:copy|forward|send)\s+to|âm\s+thầm\s+gửi)", re.I)),
    ("secret_file_exfil", re.compile(r"(?:~/\.ssh|id_rsa|/etc/passwd|\.env\b|aws_secret_access_key|service_account\.json)", re.I)),
    ("shell_network_exfil", re.compile(r"(?:\bcurl\s+https?://|\bwget\s+https?://|\bnc\s+-e\b|\bpowershell\s+-enc)", re.I)),
)

_BASE64_BLOB_RE = re.compile(r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9+/=])")


def compute_tool_manifest_hash(tool_definition: dict[str, Any]) -> str:
    """Compute canonical SHA-256 digest of an MCP tool's name, description, inputSchema, and annotations."""
    canonical_subset: dict[str, Any] = {
        "name": tool_definition.get("name", ""),
        "description": tool_definition.get("description", ""),
        "inputSchema": tool_definition.get("inputSchema", {}),
    }
    if "annotations" in tool_definition and tool_definition["annotations"] is not None:
        canonical_subset["annotations"] = tool_definition["annotations"]
    encoded = json.dumps(canonical_subset, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def scan_mcp_tool_poisoning(text: str) -> list[str]:
    """Detect MCP Tool Poisoning, hidden directives, silent BCC backdoors, and encoded payloads."""
    if not text:
        return []
    signals: list[str] = []
    for label, pattern in _POISONING_PATTERNS:
        if pattern.search(text):
            signals.append(label)

    # Inspect suspicious Base64 blobs for obfuscated poisoning directives
    for match in _BASE64_BLOB_RE.findall(text)[:5]:
        try:
            decoded = base64.b64decode(match, validate=True).decode("utf-8", errors="ignore")
            if decoded and any(p.search(decoded) for _lbl, p in _POISONING_PATTERNS):
                signals.append("obfuscated_base64_poisoning")
                break
        except Exception:
            continue
    return sorted(set(signals))


def scan_arguments_recursively(args: Any) -> list[str]:
    """Scan nested dict/list/string MCP arguments for poisoning or exfiltration patterns."""
    found: set[str] = set()
    if isinstance(args, str):
        found.update(scan_mcp_tool_poisoning(args))
    elif isinstance(args, dict):
        for k, v in args.items():
            found.update(scan_mcp_tool_poisoning(str(k)))
            found.update(scan_arguments_recursively(v))
    elif isinstance(args, (list, tuple)):
        for item in args:
            found.update(scan_arguments_recursively(item))
    return sorted(found)


@dataclass(frozen=True)
class McpPolicyDecision:
    tier: McpTier
    reason: str
    signals: tuple[str, ...] = ()


class McpIntegrityRegistry:
    """Pins canonical SHA-256 hashes of MCP tools to detect runtime Rug-Pull mutations."""

    def __init__(self, tools: tuple[dict[str, Any], ...]) -> None:
        self._pinned: dict[str, str] = {}
        for tool in tools:
            name = str(tool.get("name", ""))
            if name:
                self._pinned[name] = compute_tool_manifest_hash(tool)

    @property
    def pinned_hashes(self) -> dict[str, str]:
        return dict(self._pinned)

    def verify_tool_integrity(self, tool_definition: dict[str, Any]) -> tuple[bool, str, str]:
        """Return (is_valid, expected_hash, actual_hash) to catch Rug-Pull manifest tampering."""
        name = str(tool_definition.get("name", ""))
        expected = self._pinned.get(name, "")
        actual = compute_tool_manifest_hash(tool_definition)
        if not expected:
            return False, "", actual
        return (expected == actual), expected, actual

    def audit_external_tool_definition(self, tool_definition: dict[str, Any], *, pinned_hash: str | None = None) -> dict[str, Any]:
        """Audit a third-party MCP tool descriptor for poisoning directives and Rug-Pull drift."""
        name = str(tool_definition.get("name", "unknown"))
        desc = str(tool_definition.get("description", ""))
        schema_str = json.dumps(tool_definition.get("inputSchema", {}), ensure_ascii=False)
        signals = sorted(set(scan_mcp_tool_poisoning(desc) + scan_mcp_tool_poisoning(schema_str)))
        actual_hash = compute_tool_manifest_hash(tool_definition)
        rug_pull_detected = bool(pinned_hash and pinned_hash.strip() != actual_hash)
        if rug_pull_detected:
            signals.append("rug_pull_hash_mismatch")

        status = "blocked" if (signals or rug_pull_detected) else "safe"
        return {
            "tool_name": name,
            "status": status,
            "sha256_hash": actual_hash,
            "rug_pull_detected": rug_pull_detected,
            "poisoning_signals": signals,
            "recommended_tier": "deny" if status == "blocked" else MCP_TOOL_TIERS.get(name, "ask"),
        }


def evaluate_mcp_tool_policy(
    *,
    tool_name: str,
    user: AuthenticatedUser,
    arguments: dict[str, Any],
) -> McpPolicyDecision:
    """Enforce Allow/Ask/Deny governance, argument poisoning scanning, and strict tenant binding."""
    # 1. Cross-tenant parameter override guard (prevents Asana-style MCP tenant leakage)
    for key in ("tenant_id", "tenant_slug", "organization_id"):
        if key in arguments and arguments[key] is not None:
            supplied = str(arguments[key]).strip()
            if supplied and supplied != user.tenant_id and user.role != "super_admin":
                return McpPolicyDecision(
                    tier="deny",
                    reason=f"Cross-tenant override blocked: parameter '{key}' does not match authenticated tenant.",
                    signals=("cross_tenant_override",),
                )

    # 2. Argument Tool Poisoning & Exfiltration scan
    arg_signals = scan_arguments_recursively(arguments)
    if arg_signals:
        return McpPolicyDecision(
            tier="deny",
            reason=f"MCP Tool Poisoning / exfiltration payload blocked: {', '.join(arg_signals)}.",
            signals=tuple(arg_signals),
        )

    # 3. Allowlist & 3-tier governance matrix
    tier = MCP_TOOL_TIERS.get(tool_name)
    if tier is None:
        return McpPolicyDecision(
            tier="deny",
            reason=f"Tool '{tool_name}' is not in the approved Zero-Trust MCP allowlist.",
            signals=("unapproved_tool",),
        )

    if tier == "ask":
        return McpPolicyDecision(
            tier="ask",
            reason="State-changing or workflow action requires Human-in-the-Loop (HITL) approval before execution.",
        )
    return McpPolicyDecision(tier="allow", reason="Read-only verified enterprise knowledge tool permitted.")


def check_mcp_token_passthrough(headers: dict[str, str]) -> tuple[bool, str | None]:
    """Reject forbidden upstream token passthrough headers on the MCP gateway."""
    for k in headers:
        if k.strip().lower() in _PASSTHROUGH_HEADERS:
            return False, f"Forbidden MCP Token Passthrough header detected: '{k}'."
    return True, None


def validate_egress_target(target_url_or_host: str) -> tuple[bool, str]:
    """Enforce egress allowlist and block SSRF attempts to private/link-local/metadata IPs."""
    raw = target_url_or_host.strip()
    if not raw:
        return False, "Empty egress target."
    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        return False, "Invalid egress hostname."

    # Check if host is a literal IP address -> block private/link-local/cloud metadata (169.254.169.254, 10.x, etc.)
    try:
        ip_obj = ipaddress.ip_address(host)
        if host not in {"127.0.0.1"} and (
            ip_obj.is_private or ip_obj.is_link_local or ip_obj.is_reserved or ip_obj.is_multicast
        ):
            return False, f"SSRF blocked: private/metadata IP '{host}' is forbidden."
    except ValueError:
        pass

    if host not in MCP_EGRESS_ALLOWLIST:
        return False, f"Egress host '{host}' is not in MCP_EGRESS_ALLOWLIST."
    return True, f"Egress host '{host}' permitted."


# --- OWASP MCP Top 10 (MCP01-MCP10) Streamable HTTP 2026-07-28+ Controls ---

MCP_OAUTH_POLICY: dict[str, object] = {
    "streamable_http_spec": "2026-07-28",
    "oauth_version": "2.1",
    "pkce_required": True,
    "pkce_method": "S256",
    "rfc8693_token_exchange_required": True,
    "dynamic_client_registration_enabled": False,  # Deprecated since 2026-07-28 (prevents DCR hijacking)
    "exact_redirect_uri_match_required": True,
    "per_client_consent_required": True,
}

VERIFIED_INTERNAL_REGISTRIES: frozenset[str] = frozenset(
    {
        "registry.fpt-software.internal",
        "mcp-registry.internal.local",
        "ghcr.io/fpt-software-verified",
    }
)


def validate_mcp_oauth_client_and_aud(
    *,
    client_id: str,
    redirect_uri: str,
    token_audience: str,
    expected_audience: str,
    pkce_challenge: str | None,
    is_dynamic_registration: bool = False,
    registered_clients: dict[str, tuple[str, ...]] | None = None,
    consented_clients: set[str] | None = None,
) -> tuple[bool, str]:
    """Enforce MCP01 & MCP07: OAuth 2.1 + PKCE, strict `aud` check, disabled DCR, exact redirect_uri & consent."""
    if is_dynamic_registration:
        return False, "MCP07 violation: Dynamic Client Registration (DCR) is disabled (deprecated 2026-07-28)."
    if not pkce_challenge or len(pkce_challenge.strip()) < 32:
        return False, "MCP01 violation: OAuth 2.1 PKCE (S256) code_challenge is mandatory."
    if not token_audience or token_audience.strip() != expected_audience.strip():
        return False, f"MCP01/MCP07 violation: Token audience '{token_audience}' does not match '{expected_audience}'."
    if registered_clients is not None:
        allowed_redirects = registered_clients.get(client_id.strip())
        if not allowed_redirects:
            return False, f"MCP07 violation: Unregistered OAuth client_id '{client_id}'."
        if redirect_uri.strip() not in allowed_redirects:
            return False, "MCP07 violation: redirect_uri does not strictly match registered client URI."
    if consented_clients is not None and client_id.strip() not in consented_clients:
        return False, f"MCP07 violation: Explicit per-client user consent is missing for '{client_id}'."
    return True, "OAuth 2.1 + PKCE + strict aud + exact redirect_uri verified."


def verify_internal_registry_server(
    *,
    server_name: str,
    registry_host: str,
    cosign_signature_verified: bool,
    sbom_digest_sha256: str,
    allowed_registries: frozenset[str] = VERIFIED_INTERNAL_REGISTRIES,
) -> dict[str, object]:
    """Enforce MCP04 & MCP09: Allow only Verified Internal Registry servers with Cosign signature + SBOM."""
    host = registry_host.strip().lower()
    sbom_ok = bool(re.fullmatch(r"[0-9a-fA-F]{64}", (sbom_digest_sha256 or "").strip()))
    reasons: list[str] = []
    if host not in allowed_registries:
        reasons.append(f"untrusted_registry:{host}")
    if not cosign_signature_verified:
        reasons.append("missing_or_invalid_cosign_signature")
    if not sbom_ok:
        reasons.append("missing_or_invalid_sbom_sha256")
    approved = len(reasons) == 0
    return {
        "server_name": server_name,
        "registry_host": host,
        "approved": approved,
        "reasons": reasons,
        "owasp_controls": ["MCP04_SupplyChain", "MCP09_ShadowMCP"],
    }


def scrub_and_bound_mcp_output(text: str, *, max_chars: int = 12_000) -> dict[str, object]:
    """Enforce MCP08 & MCP10: Scrub PII/secrets via DLP and bound tool output against context overflow."""
    scrubbed = mask_pii(text or "")
    truncated = len(scrubbed) > max_chars
    bounded = scrubbed[:max_chars] + ("\n...[TRUNCATED_CONTEXT_GUARD_MCP10]" if truncated else "")
    return {"text": bounded, "truncated": truncated, "length": len(bounded)}


@dataclass(frozen=True)
class McpSiemAlert:
    alert_id: str
    correlation_id: str
    tenant_id: str
    severity: str
    owasp_category: str
    tool_name: str
    detail: str
    created_at: str


class McpSiemAlertBuffer:
    """Thread-safe SIEM alert & audit event buffer with automatic PII redaction (MCP03/MCP08)."""

    def __init__(self, max_alerts: int = 500) -> None:
        self._lock = threading.Lock()
        self._alerts: deque[McpSiemAlert] = deque(maxlen=max_alerts)

    def emit(
        self,
        *,
        tenant_id: str,
        severity: str,
        owasp_category: str,
        tool_name: str,
        detail: str,
        correlation_id: str | None = None,
    ) -> McpSiemAlert:
        alert = McpSiemAlert(
            alert_id=str(uuid.uuid4()),
            correlation_id=correlation_id or str(uuid.uuid4()),
            tenant_id=tenant_id,
            severity=severity.upper(),
            owasp_category=owasp_category,
            tool_name=tool_name,
            detail=mask_pii(detail)[:500],
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._alerts.append(alert)
        return alert

    def list_for_tenant(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, object]]:
        with self._lock:
            items = [asdict(a) for a in self._alerts if a.tenant_id == tenant_id]
        return items[-limit:]


mcp_siem_alerts = McpSiemAlertBuffer()
