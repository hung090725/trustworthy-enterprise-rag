"""Tamper-Evident Hash-Chained Audit Logs & ISO/IEC 27001 / 42001 Compliance Exporter."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import threading


@dataclass(frozen=True)
class ChainedAuditEntry:
    seq: int
    timestamp: str
    tenant_id: str
    actor_id: str
    action: str
    outcome: str
    payload_hash: str
    prev_hash: str
    entry_hash: str


def _compute_entry_hash(
    *,
    seq: int,
    timestamp: str,
    tenant_id: str,
    actor_id: str,
    action: str,
    outcome: str,
    payload_hash: str,
    prev_hash: str,
) -> str:
    raw = f"{prev_hash}|{seq}|{timestamp}|{tenant_id}|{actor_id}|{action}|{outcome}|{payload_hash}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class TamperEvidentAuditChain:
    """Append-only cryptographic hash chain per tenant for verifiable audit integrity."""

    GENESIS_HASH = "0" * 64

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._chains: dict[str, list[ChainedAuditEntry]] = {}

    def append(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        action: str,
        outcome: str,
        details: dict[str, object] | None = None,
    ) -> ChainedAuditEntry:
        payload_hash = hashlib.sha256(
            json.dumps(details or {}, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        ts = datetime.now(timezone.utc).isoformat()
        with self._lock:
            chain = self._chains.setdefault(tenant_id, [])
            seq = len(chain) + 1
            prev_hash = chain[-1].entry_hash if chain else self.GENESIS_HASH
            entry_hash = _compute_entry_hash(
                seq=seq,
                timestamp=ts,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action=action,
                outcome=outcome,
                payload_hash=payload_hash,
                prev_hash=prev_hash,
            )
            rec = ChainedAuditEntry(
                seq=seq,
                timestamp=ts,
                tenant_id=tenant_id,
                actor_id=actor_id,
                action=action,
                outcome=outcome,
                payload_hash=payload_hash,
                prev_hash=prev_hash,
                entry_hash=entry_hash,
            )
            chain.append(rec)
            return rec

    def verify_chain(self, tenant_id: str) -> dict[str, object]:
        with self._lock:
            chain = list(self._chains.get(tenant_id, []))
        expected_prev = self.GENESIS_HASH
        for idx, rec in enumerate(chain):
            if rec.prev_hash != expected_prev:
                return {"tenant_id": tenant_id, "valid": False, "length": len(chain), "tampered_seq": rec.seq}
            recomputed = _compute_entry_hash(
                seq=rec.seq,
                timestamp=rec.timestamp,
                tenant_id=rec.tenant_id,
                actor_id=rec.actor_id,
                action=rec.action,
                outcome=rec.outcome,
                payload_hash=rec.payload_hash,
                prev_hash=rec.prev_hash,
            )
            if recomputed != rec.entry_hash:
                return {"tenant_id": tenant_id, "valid": False, "length": len(chain), "tampered_seq": rec.seq}
            expected_prev = rec.entry_hash
        return {
            "tenant_id": tenant_id,
            "valid": True,
            "length": len(chain),
            "head_hash": expected_prev,
            "tampered_seq": None,
        }

    def export_iso_compliance_bundle(self, tenant_id: str) -> dict[str, object]:
        """Export structured ISO/IEC 27001 & ISO/IEC 42001 compliance evidence."""
        verification = self.verify_chain(tenant_id)
        with self._lock:
            entries = [asdict(e) for e in self._chains.get(tenant_id, [])[-50:]]
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "tenant_id": tenant_id,
            "standards": ["ISO/IEC 27001:2022", "ISO/IEC 42001:2023"],
            "controls": {
                "ISO27001_A8_24_Cryptographic_Controls": "BYOK Envelope Encryption (app/core/encryption.py)",
                "ISO27001_A8_15_Audit_Logging": verification,
                "ISO27001_A5_15_Access_Control": "RBAC + ABAC + PostgreSQL FORCE ROW LEVEL SECURITY",
                "ISO42001_AI_Risk_Management": "Multi-layer Guardrails + Automated Red Teaming",
                "ISO42001_AI_Transparency_Groundedness": "Evidence-first Citation Verification + NLI Polarity Check",
                "ISO42001_Human_Oversight": "HITL Action Approval + Knowledge Gap Review Queue",
            },
            "recent_audit_chain_entries": entries,
        }


tamper_evident_audit_chain = TamperEvidentAuditChain()
