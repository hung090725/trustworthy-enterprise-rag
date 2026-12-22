"""Event-Driven Incremental Chunk Indexing & OWASP AISVS 8.1.2 Immutable Provenance Ledger.

Implements:
- Document-level & chunk-level SHA-256 hashing so unchanged sections are never re-embedded.
- Append-only hash-chained provenance records (source object ID, writer identity, ACL snapshot,
  embedding model version, chunk strategy, parser tier) to defend against Knowledge Base
  Poisoning (MITRE ATLAS AML.T0071).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import threading


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def sha256_bytes(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


@dataclass(frozen=True)
class IncrementalDiffPlan:
    total_new_chunks: int
    reused_count: int
    changed_count: int
    changed_indices: tuple[int, ...]
    reused_hashes: tuple[str, ...]
    savings_ratio: float


def compute_incremental_chunk_diff(
    *,
    previous_hashes: Sequence[str],
    new_chunk_contents: Sequence[str],
) -> IncrementalDiffPlan:
    """Compare new chunks against prior version SHA-256 hashes so unchanged pages are not re-embedded."""
    prev_set = set(previous_hashes)
    changed_indices: list[int] = []
    reused_hashes: list[str] = []

    for idx, content in enumerate(new_chunk_contents):
        h = sha256_text(content)
        if h in prev_set:
            reused_hashes.append(h)
        else:
            changed_indices.append(idx)

    total = len(new_chunk_contents)
    reused = len(reused_hashes)
    changed = len(changed_indices)
    savings = round(reused / total, 4) if total > 0 else 0.0
    return IncrementalDiffPlan(
        total_new_chunks=total,
        reused_count=reused,
        changed_count=changed,
        changed_indices=tuple(changed_indices),
        reused_hashes=tuple(reused_hashes),
        savings_ratio=savings,
    )


@dataclass(frozen=True)
class ImmutableProvenanceRecord:
    """OWASP AISVS 8.1.2 frozen provenance snapshot defending against MITRE ATLAS AML.T0071."""

    sequence: int
    tenant_id: str
    source_object_id: str
    document_sha256: str
    chunk_hashes: tuple[str, ...]
    writer_identity: str
    acl_snapshot: dict[str, object]
    embedding_model_version: str
    chunk_strategy: str
    parser_tier: str
    recorded_at: str
    prev_record_hash: str
    record_hash: str


class AppendOnlyProvenanceLedger:
    """Append-only SHA-256 hash-chained ledger of ingestion provenance snapshots."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._records: list[ImmutableProvenanceRecord] = []

    @staticmethod
    def _compute_record_hash(payload: dict[str, object], prev_hash: str) -> str:
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(f"{prev_hash}|{canonical}".encode("utf-8")).hexdigest()

    def append(
        self,
        *,
        tenant_id: str,
        source_object_id: str,
        document_sha256: str,
        chunk_contents: Sequence[str],
        writer_identity: str,
        acl_snapshot: dict[str, object],
        embedding_model_version: str,
        chunk_strategy: str,
        parser_tier: str,
    ) -> ImmutableProvenanceRecord:
        chunk_hashes = tuple(sha256_text(c) for c in chunk_contents)
        recorded_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            seq = len(self._records) + 1
            prev_hash = self._records[-1].record_hash if self._records else "GENESIS"
            body = {
                "sequence": seq,
                "tenant_id": tenant_id,
                "source_object_id": source_object_id,
                "document_sha256": document_sha256,
                "chunk_hashes": list(chunk_hashes),
                "writer_identity": writer_identity,
                "acl_snapshot": acl_snapshot,
                "embedding_model_version": embedding_model_version,
                "chunk_strategy": chunk_strategy,
                "parser_tier": parser_tier,
                "recorded_at": recorded_at,
            }
            rec_hash = self._compute_record_hash(body, prev_hash)
            rec = ImmutableProvenanceRecord(
                sequence=seq,
                tenant_id=tenant_id,
                source_object_id=source_object_id,
                document_sha256=document_sha256,
                chunk_hashes=chunk_hashes,
                writer_identity=writer_identity,
                acl_snapshot=dict(acl_snapshot),
                embedding_model_version=embedding_model_version,
                chunk_strategy=chunk_strategy,
                parser_tier=parser_tier,
                recorded_at=recorded_at,
                prev_record_hash=prev_hash,
                record_hash=rec_hash,
            )
            self._records.append(rec)
            return rec

    def verify_chain(self) -> tuple[bool, int]:
        """Verify cryptographic integrity of the entire append-only provenance chain."""
        with self._lock:
            records = list(self._records)
        prev_hash = "GENESIS"
        for idx, rec in enumerate(records, start=1):
            if rec.sequence != idx or rec.prev_record_hash != prev_hash:
                return False, idx
            body = {
                "sequence": rec.sequence,
                "tenant_id": rec.tenant_id,
                "source_object_id": rec.source_object_id,
                "document_sha256": rec.document_sha256,
                "chunk_hashes": list(rec.chunk_hashes),
                "writer_identity": rec.writer_identity,
                "acl_snapshot": rec.acl_snapshot,
                "embedding_model_version": rec.embedding_model_version,
                "chunk_strategy": rec.chunk_strategy,
                "parser_tier": rec.parser_tier,
                "recorded_at": rec.recorded_at,
            }
            expected = self._compute_record_hash(body, prev_hash)
            if rec.record_hash != expected:
                return False, idx
            prev_hash = rec.record_hash
        return True, len(records)

    def list_for_tenant(self, tenant_id: str, *, limit: int = 50) -> list[dict[str, object]]:
        with self._lock:
            items = [asdict(r) for r in self._records if r.tenant_id == tenant_id]
        return items[-limit:]


provenance_ledger = AppendOnlyProvenanceLedger()
