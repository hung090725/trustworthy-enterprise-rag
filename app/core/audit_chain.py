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

    def append_document_access_event(
        self,
        *,
        tenant_id: str,
        actor_id: str,
        policy_version: str,
        acl_version: int,
        granted_doc_ids: list[str],
        denied_doc_ids: list[str],
        model_id: str,
        data_residency_region: str,
        nli_score: float | None = None,
        hitl_decision: str | None = None,
    ) -> ChainedAuditEntry:
        """Record full document-level retrieval & governance evidence (ISO/IEC 42001 A.6.2.6, A.6.2.8, A.7.5, A.9.2, A.9.4)."""
        return self.append(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="document_level_rag_access",
            outcome="granted" if granted_doc_ids else "denied_or_abstained",
            details={
                "policy_version": policy_version,
                "acl_version": acl_version,
                "granted_doc_ids": granted_doc_ids,
                "denied_doc_ids": denied_doc_ids,
                "model_id": model_id,
                "data_residency_region": data_residency_region,
                "nli_score": nli_score,
                "hitl_decision": hitl_decision,
                "iso42001_controls": ["A.6.2.6", "A.6.2.8", "A.7.5", "A.9.2", "A.9.4"],
            },
        )

    def create_worm_anchor_snapshot(self, tenant_id: str, *, worm_bucket: str = "s3://fpt-audit-worm-lock") -> dict[str, object]:
        """Generate immutable WORM root anchor payload for periodic S3 Object Lock / MinIO anchoring."""
        status = self.verify_chain(tenant_id)
        return {
            "anchor_timestamp": datetime.now(timezone.utc).isoformat(),
            "tenant_id": tenant_id,
            "worm_target": worm_bucket,
            "chain_valid": status["valid"],
            "chain_length": status["length"],
            "anchored_head_hash": status.get("head_hash", self.GENESIS_HASH),
        }

    def export_iso42001_soa_and_dpia_form10(self, tenant_id: str) -> dict[str, object]:
        """Auto-generate ISO/IEC 42001:2023 Statement of Applicability (38 controls) & Decree 356/2025 Form 10 DPIA/CTIA."""
        return {
            "tenant_id": tenant_id,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "iso42001_soa": {
                "standard": "ISO/IEC 42001:2023 Annex A",
                "total_controls": 38,
                "key_evidenced_controls": {
                    "A.6.2.6": "Operation & monitoring of AI system (W3C Tracing + Prometheus SLOs)",
                    "A.6.2.8": "AI system event logging (Tamper-Evident SHA-256 Hash Chain + WORM Anchor)",
                    "A.7.5": "Data provenance (OWASP AISVS 8.1.2 Append-Only Provenance Ledger)",
                    "A.9.2": "Processes for responsible use of AI (Calibrated Abstention + NLI Verifier)",
                    "A.9.4": "Intended use & human oversight (LangGraph Per-Call HITL Interrupt)",
                },
            },
            "vietnam_dpia_ctia_form10": {
                "legal_basis": "Law 91/2025/QH15 & Decree 356/2025/ND-CP (Form 10)",
                "data_residency": "Vietnam (VN:DeepSeek-V4.1-Flash) or Air-Gapped Local Ollama",
                "erasure_mechanism": "Article 14 Crypto-Shredding (app/core/encryption.py)",
                "pii_controls": "VN CCCD/MST/Phone/Bank + JP My Number Mod-11 + Reversible Vault DLP",
                "audit_integrity": self.verify_chain(tenant_id),
            },
        }


tamper_evident_audit_chain = TamperEvidentAuditChain()
