"""Tenant- and RBAC-isolated TTL Answer Cache to reduce LLM latency and token cost safely."""

from collections import OrderedDict
from dataclasses import dataclass
import hashlib
import threading
import time
import unicodedata

from app.rag.evidence_first import EvidenceFirstResult
from app.retrieval.hybrid import RetrievedEvidence


@dataclass(frozen=True)
class _CacheEntry:
    result: EvidenceFirstResult
    hits: tuple[RetrievedEvidence, ...]
    data_source: str
    expires_at: float


class TenantScopedAnswerCache:
    """Thread-safe LRU + TTL cache keyed strictly by (tenant, role, department, data_source, query)."""

    def __init__(self, *, max_entries: int = 256, ttl_seconds: int = 300) -> None:
        self.max_entries = max(1, max_entries)
        self.ttl_seconds = max(1, ttl_seconds)
        self._store: OrderedDict[str, _CacheEntry] = OrderedDict()
        self._lock = threading.Lock()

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
    ) -> str:
        norm_q = " ".join(unicodedata.normalize("NFC", question).strip().lower().split())
        raw = f"{tenant_id}|{role}|{department or ''}|db={use_db}|k={top_k}|{llm_key}|{norm_q}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def get(self, key: str) -> tuple[EvidenceFirstResult, list[RetrievedEvidence], str] | None:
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


rag_answer_cache = TenantScopedAnswerCache()
