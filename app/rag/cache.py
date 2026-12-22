"""Tenant- and RBAC-isolated TTL Answer Cache with optional Valkey/Redis distributed backend."""

from collections import OrderedDict
from dataclasses import asdict, dataclass
import hashlib
import json
import re
import threading
import time
import unicodedata

from app.core.config import settings
from app.rag.evidence_first import CitationVerification, EvidenceFirstResult
from app.retrieval.hybrid import EvidenceCandidate, RetrievedEvidence

_PUNCT_RE = re.compile(r"[?!.,;:]+$")


@dataclass(frozen=True)
class _CacheEntry:
    result: EvidenceFirstResult
    hits: tuple[RetrievedEvidence, ...]
    data_source: str
    expires_at: float


def _serialize_payload(
    result: EvidenceFirstResult,
    hits: list[RetrievedEvidence],
    data_source: str,
) -> str:
    payload = {
        "result": {
            "question": result.question,
            "status": result.status,
            "answer": result.answer,
            "verification_ratio": result.verification_ratio,
            "verified_claims": [asdict(c) for c in result.verified_claims],
            "rejected_claims": [asdict(c) for c in result.rejected_claims],
            "has_contradiction": result.has_contradiction,
            "contradiction_note": result.contradiction_note,
            "source_count": result.source_count,
        },
        "hits": [
            {
                "candidate": asdict(h.candidate),
                "vector_score": h.vector_score,
                "lexical_score": h.lexical_score,
                "rrf_score": h.rrf_score,
                "rank": h.rank,
            }
            for h in hits
        ],
        "data_source": data_source,
    }
    return json.dumps(payload, ensure_ascii=False)


def _deserialize_payload(raw: str) -> tuple[EvidenceFirstResult, list[RetrievedEvidence], str]:
    data = json.loads(raw)
    r = data["result"]
    result = EvidenceFirstResult(
        question=r["question"],
        status=r["status"],
        answer=r["answer"],
        verification_ratio=float(r["verification_ratio"]),
        verified_claims=tuple(CitationVerification(**c) for c in r.get("verified_claims", [])),
        rejected_claims=tuple(CitationVerification(**c) for c in r.get("rejected_claims", [])),
        has_contradiction=bool(r.get("has_contradiction", False)),
        contradiction_note=r.get("contradiction_note"),
        source_count=int(r.get("source_count", 0)),
    )
    hits = [
        RetrievedEvidence(
            candidate=EvidenceCandidate(**h["candidate"]),
            vector_score=float(h["vector_score"]),
            lexical_score=float(h["lexical_score"]),
            rrf_score=float(h["rrf_score"]),
            rank=int(h["rank"]),
        )
        for h in data.get("hits", [])
    ]
    return result, hits, str(data["data_source"])


def compute_policy_acl_hash(principals: tuple[str, ...] | list[str]) -> str:
    """Compute deterministic SHA-256 hash of sorted ACL principals for collision-free cache namespacing."""
    normalized = "|".join(sorted({str(p).strip().lower() for p in principals if str(p).strip()}))
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:24]


class TenantScopedAnswerCache:
    """Thread-safe LRU + TTL cache keyed strictly by (tenant, role, department, data_source, query).

    Uses Valkey/Redis automatically when REDIS_URL is configured so multiple API containers
    share cached verified answers across horizontal replicas.
    """

    def __init__(self, *, max_entries: int = 256, ttl_seconds: int = 300) -> None:
        self.max_entries = max(1, max_entries)
        self.ttl_seconds = max(1, ttl_seconds)
        self._store: OrderedDict[str, _CacheEntry] = OrderedDict()
        self._tenant_versions: dict[str, int] = {}
        self._lock = threading.Lock()

    def get_tenant_version(self, tenant_id: str) -> int:
        """Return current cache epoch for tenant_id (from Valkey/Redis if configured)."""
        if settings.redis_url:
            try:
                from app.core.distributed_store import get_distributed_store

                raw = get_distributed_store().get(f"rag_cache:tver:{tenant_id}")
                if raw is not None:
                    return int(raw)
            except Exception:
                pass
        with self._lock:
            return self._tenant_versions.get(tenant_id, 1)

    def bump_tenant_version(self, tenant_id: str) -> int:
        """Invalidate all cached answers for a tenant across all API replicas in O(1)."""
        with self._lock:
            new_ver = self._tenant_versions.get(tenant_id, 1) + 1
            self._tenant_versions[tenant_id] = new_ver
        if settings.redis_url:
            try:
                from app.core.distributed_store import get_distributed_store

                return get_distributed_store().incr_with_ttl(f"rag_cache:tver:{tenant_id}", 86400 * 30)
            except Exception:
                pass
        return new_ver

    @staticmethod
    def build_key(
        *,
        tenant_id: str,
        role: str,
        department: str | None,
        use_db: bool,
        top_k: int,
        question: str,
        llm_key: str = "",
        tenant_version: int = 1,
        policy_acl_hash: str = "",
        acl_version: int = 1,
        as_of_date_bucket: str = "",
    ) -> str:
        norm_q = " ".join(unicodedata.normalize("NFC", question).strip().lower().split())
        norm_q = _PUNCT_RE.sub("", norm_q).strip()
        raw = (
            f"{tenant_id}|v={tenant_version}|acl_v={acl_version}|acl_h={policy_acl_hash}"
            f"|as_of={as_of_date_bucket}|{role}|{department or ''}|db={use_db}|k={top_k}|{llm_key}|{norm_q}"
        )
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get_authorized(
        self,
        key: str,
        *,
        expected_tenant_id: str,
    ) -> tuple[EvidenceFirstResult, list[RetrievedEvidence], str] | None:
        """ACL-aware cache hit re-verification: verify tenant ownership & canary integrity on every hit."""
        cached = self.get(key)
        if cached is None:
            return None
        result, hits, data_source = cached
        # Re-verify every cached hit belongs strictly to expected_tenant_id
        for h in hits:
            if h.candidate.tenant_id != expected_tenant_id:
                return None
        # Canary leak guard on cache hit
        from app.retrieval.graph_rag import tenant_canary_registry

        leaked = tenant_canary_registry.scan_response_for_cross_tenant_leak(
            active_tenant_id=expected_tenant_id,
            retrieved_texts=[result.answer, *(h.candidate.content for h in hits)],
        )
        if leaked:
            return None
        return result, hits, data_source

    def get(self, key: str) -> tuple[EvidenceFirstResult, list[RetrievedEvidence], str] | None:
        if settings.redis_url:
            try:
                from app.core.distributed_store import get_distributed_store

                raw = get_distributed_store().get(f"rag_cache:{key}")
                if raw is not None:
                    return _deserialize_payload(raw)
            except Exception:
                pass
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            if entry.expires_at <= now:
                del self._store[key]
                return None
            self._store.move_to_end(key)
            return entry.result, list(entry.hits), entry.data_source

    def set(
        self,
        key: str,
        *,
        result: EvidenceFirstResult,
        hits: list[RetrievedEvidence],
        data_source: str,
    ) -> None:
        if settings.redis_url:
            try:
                from app.core.distributed_store import get_distributed_store

                get_distributed_store().set(
                    f"rag_cache:{key}",
                    _serialize_payload(result, hits, data_source),
                    ttl_seconds=self.ttl_seconds,
                )
            except Exception:
                pass
        now = time.monotonic()
        with self._lock:
            self._store[key] = _CacheEntry(
                result=result,
                hits=tuple(hits),
                data_source=data_source,
                expires_at=now + self.ttl_seconds,
            )
            self._store.move_to_end(key)
            while len(self._store) > self.max_entries:
                self._store.popitem(last=False)

    def invalidate_all(self) -> None:
        with self._lock:
            self._store.clear()
            for tid in list(self._tenant_versions):
                self._tenant_versions[tid] += 1


rag_answer_cache = TenantScopedAnswerCache()
