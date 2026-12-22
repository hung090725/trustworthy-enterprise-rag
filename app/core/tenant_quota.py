"""SaaS Subscription Plans, Tenant Quota Enforcement, and Monthly Billing Usage Tracking."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timezone
import threading

from app.core.exceptions import AuthorizationError


@dataclass(frozen=True)
class SaasPlanLimits:
    plan_name: str
    max_documents: int
    max_ocr_pages_monthly: int
    max_queries_monthly: int
    monthly_budget_usd: float


SAAS_PLANS: dict[str, SaasPlanLimits] = {
    "starter": SaasPlanLimits(
        plan_name="starter",
        max_documents=500,
        max_ocr_pages_monthly=500,
        max_queries_monthly=10_000,
        monthly_budget_usd=25.0,
    ),
    "pro": SaasPlanLimits(
        plan_name="pro",
        max_documents=10_000,
        max_ocr_pages_monthly=5_000,
        max_queries_monthly=100_000,
        monthly_budget_usd=250.0,
    ),
    "enterprise": SaasPlanLimits(
        plan_name="enterprise",
        max_documents=500_000,
        max_ocr_pages_monthly=100_000,
        max_queries_monthly=5_000_000,
        monthly_budget_usd=5000.0,
    ),
}


@dataclass(frozen=True)
class TenantUsageState:
    tenant_id: str
    plan_name: str
    billing_month: str
    queries_used: int = 0
    ocr_pages_used: int = 0
    documents_count: int = 0
    estimated_spend_usd: float = 0.0


def _current_month() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m")


class TenantQuotaManager:
    """Thread-safe SaaS plan & monthly quota manager per tenant."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._plans: dict[str, str] = {}
        self._usage: dict[str, TenantUsageState] = {}

    def _get_or_init_locked(self, tenant_id: str) -> TenantUsageState:
        month = _current_month()
        plan = self._plans.get(tenant_id, "enterprise")
        st = self._usage.get(tenant_id)
        if st is None or st.billing_month != month:
            st = TenantUsageState(tenant_id=tenant_id, plan_name=plan, billing_month=month)
            self._usage[tenant_id] = st
        elif st.plan_name != plan:
            st = replace(st, plan_name=plan)
            self._usage[tenant_id] = st
        return st

    def set_plan(self, tenant_id: str, plan_name: str) -> TenantUsageState:
        clean = plan_name.strip().lower()
        if clean not in SAAS_PLANS:
            raise ValueError(f"Unsupported plan '{plan_name}'. Allowed: {sorted(SAAS_PLANS)}")
        with self._lock:
            self._plans[tenant_id] = clean
            return self._get_or_init_locked(tenant_id)

    def check_and_consume_query(self, tenant_id: str) -> TenantUsageState:
        with self._lock:
            st = self._get_or_init_locked(tenant_id)
            limits = SAAS_PLANS[st.plan_name]
            if st.queries_used >= limits.max_queries_monthly:
                raise AuthorizationError(
                    f"Tenant '{tenant_id}' exceeded monthly query quota ({limits.max_queries_monthly}) for plan '{st.plan_name}'."
                )
            if st.estimated_spend_usd >= limits.monthly_budget_usd:
                raise AuthorizationError(
                    f"Tenant '{tenant_id}' exceeded monthly USD budget (${limits.monthly_budget_usd}) for plan '{st.plan_name}'."
                )
            updated = replace(st, queries_used=st.queries_used + 1)
            self._usage[tenant_id] = updated
            return updated

    def check_and_consume_document(self, tenant_id: str, *, ocr_pages: int = 0) -> TenantUsageState:
        with self._lock:
            st = self._get_or_init_locked(tenant_id)
            limits = SAAS_PLANS[st.plan_name]
            if st.documents_count >= limits.max_documents:
                raise AuthorizationError(
                    f"Tenant '{tenant_id}' exceeded document limit ({limits.max_documents}) for plan '{st.plan_name}'."
                )
            if ocr_pages > 0 and (st.ocr_pages_used + ocr_pages) > limits.max_ocr_pages_monthly:
                raise AuthorizationError(
                    f"Tenant '{tenant_id}' exceeded monthly OCR page quota ({limits.max_ocr_pages_monthly})."
                )
            updated = replace(
                st,
                documents_count=st.documents_count + 1,
                ocr_pages_used=st.ocr_pages_used + max(0, ocr_pages),
            )
            self._usage[tenant_id] = updated
            return updated

    def record_spend(self, tenant_id: str, cost_usd: float) -> None:
        if cost_usd <= 0:
            return
        with self._lock:
            st = self._get_or_init_locked(tenant_id)
            self._usage[tenant_id] = replace(
                st,
                estimated_spend_usd=round(st.estimated_spend_usd + float(cost_usd), 8),
            )

    def get_billing_summary(self, tenant_id: str) -> dict[str, object]:
        with self._lock:
            st = self._get_or_init_locked(tenant_id)
            limits = SAAS_PLANS[st.plan_name]
            return {
                "usage": asdict(st),
                "limits": asdict(limits),
                "remaining": {
                    "queries": max(0, limits.max_queries_monthly - st.queries_used),
                    "documents": max(0, limits.max_documents - st.documents_count),
                    "ocr_pages": max(0, limits.max_ocr_pages_monthly - st.ocr_pages_used),
                    "budget_usd": round(max(0.0, limits.monthly_budget_usd - st.estimated_spend_usd), 6),
                },
            }


tenant_quota_manager = TenantQuotaManager()
