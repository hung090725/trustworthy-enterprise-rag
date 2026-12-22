"""Tenant-scoped API Keys for RAG-as-a-Service (CRM/ERP/HRM) with cost & rate quota enforcement."""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timezone
import hashlib
import secrets
import threading
import uuid

from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import VALID_ROLES, AuthenticatedUser


@dataclass(frozen=True)
class TenantApiKeyRecord:
    key_id: str
    tenant_id: str
    name: str
    key_prefix: str
    key_hash: str
    role: str
    department: str | None
    monthly_budget_usd: float
    spent_usd: float
    daily_request_limit: int
    requests_today: int
    usage_day: str
    revoked: bool
    created_at: str


def _hash_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _today_utc() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class TenantApiKeyManager:
    """Thread-safe store for tenant API keys with SHA-256 hashing and USD/request quotas."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._by_id: dict[str, TenantApiKeyRecord] = {}
        self._id_by_hash: dict[str, str] = {}

    def issue_key(
        self,
        *,
        tenant_id: str,
        name: str,
        role: str = "viewer",
        department: str | None = None,
        monthly_budget_usd: float = 10.0,
        daily_request_limit: int = 1000,
    ) -> tuple[TenantApiKeyRecord, str]:
        clean_role = role.strip().lower()
        if clean_role not in VALID_ROLES:
            raise ValueError(f"Invalid role '{role}' for API key.")
        if monthly_budget_usd < 0 or daily_request_limit < 1:
            raise ValueError("monthly_budget_usd must be >= 0 and daily_request_limit >= 1.")

        prefix = f"rag_live_{secrets.token_hex(4)}"
        raw_key = f"{prefix}_{secrets.token_urlsafe(24)}"
        rec = TenantApiKeyRecord(
            key_id=str(uuid.uuid4()),
            tenant_id=tenant_id,
            name=name.strip() or "integration-key",
            key_prefix=prefix,
            key_hash=_hash_key(raw_key),
            role=clean_role,
            department=department.strip().lower() if department and department.strip() else None,
            monthly_budget_usd=round(float(monthly_budget_usd), 6),
            spent_usd=0.0,
            daily_request_limit=int(daily_request_limit),
            requests_today=0,
            usage_day=_today_utc(),
            revoked=False,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._by_id[rec.key_id] = rec
            self._id_by_hash[rec.key_hash] = rec.key_id
        return rec, raw_key

    def authenticate_and_consume(self, raw_key: str) -> tuple[AuthenticatedUser, TenantApiKeyRecord]:
        digest = _hash_key(raw_key.strip())
        today = _today_utc()
        with self._lock:
            kid = self._id_by_hash.get(digest)
            if kid is None:
                raise AuthenticationError("Invalid API key.")
            rec = self._by_id[kid]
            if rec.revoked:
                raise AuthenticationError("API key has been revoked.")
            req_count = rec.requests_today if rec.usage_day == today else 0
            if req_count >= rec.daily_request_limit:
                raise AuthorizationError("Tenant API key daily request quota exceeded.")
            if rec.monthly_budget_usd > 0 and rec.spent_usd >= rec.monthly_budget_usd:
                raise AuthorizationError("Tenant API key monthly USD budget exceeded.")
            updated = replace(rec, requests_today=req_count + 1, usage_day=today)
            self._by_id[kid] = updated

        user = AuthenticatedUser(
            user_id=f"apikey:{updated.key_id}",
            tenant_id=updated.tenant_id,
            role=updated.role,
            department=updated.department,
        )
        return user, updated

    def record_spend(self, key_id: str, cost_usd: float) -> None:
        if cost_usd <= 0:
            return
        with self._lock:
            rec = self._by_id.get(key_id)
            if rec is not None:
                self._by_id[key_id] = replace(rec, spent_usd=round(rec.spent_usd + float(cost_usd), 8))

    def list_keys(self, tenant_id: str) -> list[TenantApiKeyRecord]:
        with self._lock:
            return [r for r in self._by_id.values() if r.tenant_id == tenant_id]

    def revoke_key(self, *, tenant_id: str, key_id: str) -> TenantApiKeyRecord:
        with self._lock:
            rec = self._by_id.get(key_id)
            if rec is None or rec.tenant_id != tenant_id:
                raise KeyError(f"API key '{key_id}' not found in tenant.")
            updated = replace(rec, revoked=True)
            self._by_id[key_id] = updated
            return updated


tenant_api_key_manager = TenantApiKeyManager()
