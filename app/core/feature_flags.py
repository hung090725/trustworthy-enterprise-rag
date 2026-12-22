"""Production Feature Flags: disable immature/RAM-only stubs by default while keeping security shields ON."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import os


def _env_flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class FeatureFlags:
    # Security & data-integrity shields (ON by default)
    pgvector_iterative_scan: bool = True
    vietnamese_pii_redaction: bool = True
    mcp_zero_trust_guard: bool = True
    mcp_read_only_default: bool = True
    hitl_required_for_writes: bool = True
    # Experimental / RAM-only stubs (OFF by default to prevent misleading users in production)
    experimental_graph_memory_ram: bool = False
    unaudited_voice_clone: bool = False
    auto_write_without_hitl: bool = False
    legacy_gemini_25_models: bool = False

    def to_dict(self) -> dict[str, bool]:
        return asdict(self)


def load_feature_flags() -> FeatureFlags:
    return FeatureFlags(
        pgvector_iterative_scan=_env_flag("FF_PGVECTOR_ITERATIVE_SCAN", True),
        vietnamese_pii_redaction=_env_flag("FF_VIETNAMESE_PII_REDACTION", True),
        mcp_zero_trust_guard=_env_flag("FF_MCP_ZERO_TRUST_GUARD", True),
        mcp_read_only_default=_env_flag("FF_MCP_READ_ONLY_DEFAULT", True),
        hitl_required_for_writes=_env_flag("FF_HITL_REQUIRED_FOR_WRITES", True),
        experimental_graph_memory_ram=_env_flag("FF_EXPERIMENTAL_GRAPH_MEMORY", False),
        unaudited_voice_clone=_env_flag("FF_UNAUDITED_VOICE_CLONE", False),
        auto_write_without_hitl=_env_flag("FF_AUTO_WRITE_WITHOUT_HITL", False),
        legacy_gemini_25_models=False,  # Permanently retired end-of-2026
    )


feature_flags = load_feature_flags()
