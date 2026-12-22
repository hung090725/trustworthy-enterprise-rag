"""Configurable LLM & Infrastructure Cost Accounting (Phase 13)."""

from dataclasses import dataclass
import os
import threading

from app.core.exceptions import AuthorizationError


@dataclass(frozen=True)
class LLMPricingRecord:
    """Configurable pricing record distinguishing API charges, quota tier, and infra compute."""

    provider: str
    model_name: str
    model_version: str
    billing_mode: str  # "free_tier_quota" | "paid_api" | "local_inference"
    effective_date: str
    input_cost_per_1m_tokens_usd: float
    output_cost_per_1m_tokens_usd: float
    infra_cost_per_1m_tokens_usd: float
    currency: str
    source: str
    pricing_assumptions: str


_DEFAULT_LLM_PRICING: tuple[LLMPricingRecord, ...] = (
    LLMPricingRecord(
        provider="gemini",
        model_name="gemini-3.5-flash-lite",
        model_version="v1",
        billing_mode="free_tier_quota",
        effective_date="2026-01-01",
        input_cost_per_1m_tokens_usd=0.075,
        output_cost_per_1m_tokens_usd=0.30,
        infra_cost_per_1m_tokens_usd=0.01,
        currency="USD",
        source="Configurable baseline (override via LLM_INPUT_COST_PER_1M_USD / LLM_OUTPUT_COST_PER_1M_USD)",
        pricing_assumptions="Free-tier dev usage is $0 billed up to RPM/RPD quota; shadow unit rate models production paid-tier spend.",
    ),
    LLMPricingRecord(
        provider="gemini",
        model_name="gemini-2.5-flash",
        model_version="v1",
        billing_mode="free_tier_quota",
        effective_date="2026-01-01",
        input_cost_per_1m_tokens_usd=0.15,
        output_cost_per_1m_tokens_usd=0.60,
        infra_cost_per_1m_tokens_usd=0.01,
        currency="USD",
        source="Configurable baseline (override via env vars)",
        pricing_assumptions="Models estimated paid-tier equivalent cost even when running under free-tier quota.",
    ),
    LLMPricingRecord(
        provider="ollama",
        model_name="qwen2.5:7b",
        model_version="local",
        billing_mode="local_inference",
        effective_date="2026-01-01",
        input_cost_per_1m_tokens_usd=0.0,
        output_cost_per_1m_tokens_usd=0.0,
        infra_cost_per_1m_tokens_usd=0.05,
        currency="USD",
        source="Internal compute estimate (self-hosted CPU/GPU)",
        pricing_assumptions="Zero external API fee; accounts for local/container compute amortization.",
    ),
)


@dataclass(frozen=True)
class OperationCostEstimate:
    """Breakdown of estimated provider API cost vs infrastructure cost for one operation."""

    provider: str
    model_name: str
    billing_mode: str
    input_tokens: int
    output_tokens: int
    estimated_api_cost_usd: float
    estimated_infra_cost_usd: float
    estimated_total_cost_usd: float
    actual_billed_usd: float


def resolve_llm_pricing(
    *,
    model_name: str,
    provider_name: str | None = None,
) -> LLMPricingRecord:
    """Resolve configurable pricing rule with optional environment overrides."""
    inferred_provider = provider_name or ("ollama" if ":" in model_name or "qwen" in model_name.lower() else "gemini")
    matched: LLMPricingRecord | None = None
    for rule in _DEFAULT_LLM_PRICING:
        if rule.model_name == model_name:
            matched = rule
            break
    if matched is None:
        matched = LLMPricingRecord(
            provider=inferred_provider,
            model_name=model_name,
            model_version="custom",
            billing_mode="local_inference" if inferred_provider == "ollama" else "paid_api",
            effective_date="2026-01-01",
            input_cost_per_1m_tokens_usd=0.0 if inferred_provider == "ollama" else 0.15,
            output_cost_per_1m_tokens_usd=0.0 if inferred_provider == "ollama" else 0.60,
            infra_cost_per_1m_tokens_usd=0.05 if inferred_provider == "ollama" else 0.01,
            currency="USD",
            source="Fallback configurable rule",
            pricing_assumptions="Override via LLM_INPUT_COST_PER_1M_USD and LLM_OUTPUT_COST_PER_1M_USD.",
        )

    env_in = os.getenv("LLM_INPUT_COST_PER_1M_USD")
    env_out = os.getenv("LLM_OUTPUT_COST_PER_1M_USD")
    env_infra = os.getenv("LLM_INFRA_COST_PER_1M_USD")
    return LLMPricingRecord(
        provider=matched.provider,
        model_name=matched.model_name,
        model_version=matched.model_version,
        billing_mode=matched.billing_mode,
        effective_date=matched.effective_date,
        input_cost_per_1m_tokens_usd=float(env_in) if env_in else matched.input_cost_per_1m_tokens_usd,
        output_cost_per_1m_tokens_usd=float(env_out) if env_out else matched.output_cost_per_1m_tokens_usd,
        infra_cost_per_1m_tokens_usd=float(env_infra) if env_infra else matched.infra_cost_per_1m_tokens_usd,
        currency=matched.currency,
        source=matched.source,
        pricing_assumptions=matched.pricing_assumptions,
    )


def estimate_llm_operation_cost(
    *,
    model_name: str,
    input_tokens: int,
    output_tokens: int,
    provider_name: str | None = None,
) -> OperationCostEstimate:
    """Compute conservative estimated API + infra cost without claiming free-tier billed $0 equals zero cost."""
    rule = resolve_llm_pricing(model_name=model_name, provider_name=provider_name)
    in_tok = max(0, input_tokens)
    out_tok = max(0, output_tokens)
    api_cost = (in_tok / 1_000_000.0) * rule.input_cost_per_1m_tokens_usd + (
        out_tok / 1_000_000.0
    ) * rule.output_cost_per_1m_tokens_usd
    infra_cost = ((in_tok + out_tok) / 1_000_000.0) * rule.infra_cost_per_1m_tokens_usd
    total_cost = api_cost + infra_cost
    actual_billed = 0.0 if rule.billing_mode in {"free_tier_quota", "local_inference"} else api_cost
    return OperationCostEstimate(
        provider=rule.provider,
        model_name=rule.model_name,
        billing_mode=rule.billing_mode,
        input_tokens=in_tok,
        output_tokens=out_tok,
        estimated_api_cost_usd=round(api_cost, 8),
        estimated_infra_cost_usd=round(infra_cost, 8),
        estimated_total_cost_usd=round(total_cost, 8),
        actual_billed_usd=round(actual_billed, 8),
    )


@dataclass(frozen=True)
class BudgetEvaluation:
    scope_key: str
    spent_usd: float
    monthly_cap_usd: float
    utilization_ratio: float
    soft_cap_triggered: bool
    hard_cap_exceeded: bool
    auto_downgrade: bool
    warning_message: str | None


class AdaptiveFinOpsGuard:
    """Per-tenant & per-department Soft (80%) / Hard (100%) budget cap with auto-downgrade."""

    def __init__(self, *, soft_cap_ratio: float = 0.80, default_cap_usd: float = 5000.0) -> None:
        self.soft_cap_ratio = soft_cap_ratio
        self.default_cap_usd = default_cap_usd
        self._lock = threading.Lock()
        self._caps: dict[str, float] = {}
        self._spend: dict[str, float] = {}

    @staticmethod
    def _scope(tenant_id: str, department: str | None = None) -> str:
        return f"{tenant_id}:{department.strip().lower()}" if department and department.strip() else tenant_id

    def set_budget_cap(self, tenant_id: str, monthly_cap_usd: float, *, department: str | None = None) -> None:
        if monthly_cap_usd <= 0:
            raise ValueError("monthly_cap_usd must be > 0")
        with self._lock:
            self._caps[self._scope(tenant_id, department)] = float(monthly_cap_usd)

    def record_spend(self, tenant_id: str, cost_usd: float, *, department: str | None = None) -> float:
        if cost_usd <= 0:
            return self.evaluate(tenant_id, department=department).spent_usd
        key = self._scope(tenant_id, department)
        with self._lock:
            self._spend[key] = round(self._spend.get(key, 0.0) + float(cost_usd), 8)
            return self._spend[key]

    def evaluate(self, tenant_id: str, *, department: str | None = None, enforce_hard_cap: bool = False) -> BudgetEvaluation:
        key = self._scope(tenant_id, department)
        with self._lock:
            cap = self._caps.get(key, self._caps.get(tenant_id, self.default_cap_usd))
            spent = self._spend.get(key, 0.0)
        ratio = round(spent / cap, 4) if cap > 0 else 0.0
        soft = ratio >= self.soft_cap_ratio
        hard = ratio >= 1.0
        if hard and enforce_hard_cap:
            raise AuthorizationError(
                f"FinOps Hard Budget Cap reached for '{key}' (${spent:.4f} / ${cap:.2f})."
            )
        warning = (
            f"Cảnh báo FinOps: Đã dùng {ratio * 100:.1f}% ngân sách tháng (${spent:.4f}/${cap:.2f}), tự động hạ bậc model tiết kiệm."
            if soft
            else None
        )
        return BudgetEvaluation(
            scope_key=key,
            spent_usd=spent,
            monthly_cap_usd=cap,
            utilization_ratio=ratio,
            soft_cap_triggered=soft,
            hard_cap_exceeded=hard,
            auto_downgrade=soft,
            warning_message=warning,
        )


finops_budget_guard = AdaptiveFinOpsGuard()


def calculate_metered_cost_with_thinking(
    *,
    input_tokens: int,
    cached_tokens: int = 0,
    output_tokens: int = 0,
    thinking_tokens: int = 0,
    embedding_tokens: int = 0,
    input_rate_per_1m: float = 0.28,
    cached_rate_per_1m: float = 0.003,
    output_rate_per_1m: float = 1.20,
    embedding_rate_per_1m: float = 0.07,
) -> dict[str, float | int]:
    """Account for ALL token meters (input, cached, output, thinking, embedding) to prevent OWASP LLM10 surprises."""
    non_cached_in = max(0, int(input_tokens) - max(0, int(cached_tokens)))
    billable_out = max(0, int(output_tokens)) + max(0, int(thinking_tokens))
    in_cost = (non_cached_in / 1_000_000.0) * input_rate_per_1m
    cached_cost = (max(0, int(cached_tokens)) / 1_000_000.0) * cached_rate_per_1m
    out_cost = (billable_out / 1_000_000.0) * output_rate_per_1m
    emb_cost = (max(0, int(embedding_tokens)) / 1_000_000.0) * embedding_rate_per_1m
    total = round(in_cost + cached_cost + out_cost + emb_cost, 8)
    return {
        "non_cached_input_tokens": non_cached_in,
        "cached_tokens": max(0, int(cached_tokens)),
        "billable_output_and_thinking_tokens": billable_out,
        "embedding_tokens": max(0, int(embedding_tokens)),
        "total_cost_usd": total,
    }


class ProjectFinOpsChargebackLedger:
    """Tracks hard spend caps & monthly PM Chargeback/Showback by (tenant_id, project_code, user_id)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._hard_caps: dict[str, float] = {}
        self._spend: dict[tuple[str, str, str], float] = {}

    def set_project_hard_cap(self, *, tenant_id: str, project_code: str, hard_cap_usd: float) -> None:
        with self._lock:
            self._hard_caps[f"{tenant_id}:{project_code}"] = float(hard_cap_usd)

    def record_and_enforce(
        self,
        *,
        tenant_id: str,
        project_code: str,
        user_id: str,
        cost_usd: float,
    ) -> float:
        key = (tenant_id, project_code, user_id)
        cap_key = f"{tenant_id}:{project_code}"
        with self._lock:
            proj_total = sum(v for (t, p, _u), v in self._spend.items() if t == tenant_id and p == project_code)
            cap = self._hard_caps.get(cap_key)
            if cap is not None and (proj_total + cost_usd) > cap:
                raise AuthorizationError(
                    f"OWASP LLM10 Hard Spend Cap exceeded for project '{project_code}' (${proj_total + cost_usd:.4f} > ${cap:.2f})."
                )
            self._spend[key] = round(self._spend.get(key, 0.0) + max(0.0, float(cost_usd)), 8)
            return round(proj_total + max(0.0, float(cost_usd)), 8)

    def export_monthly_pm_chargeback(self, tenant_id: str) -> dict[str, object]:
        with self._lock:
            by_project: dict[str, float] = {}
            by_user: dict[str, float] = {}
            for (t, p, u), v in self._spend.items():
                if t != tenant_id:
                    continue
                by_project[p] = round(by_project.get(p, 0.0) + v, 6)
                by_user[u] = round(by_user.get(u, 0.0) + v, 6)
        return {
            "tenant_id": tenant_id,
            "total_usd": round(sum(by_project.values()), 6),
            "chargeback_by_project": by_project,
            "showback_by_user": by_user,
        }


project_chargeback_ledger = ProjectFinOpsChargebackLedger()


def calculate_enterprise_tco_roi(
    *,
    seats: int,
    queries_per_engineer_month: int = 660,
    hours_saved_per_sprint: float = 4.0,
    sprints_per_year: int = 24,
    fully_loaded_hourly_vnd: float = 263_270.0,
    fx_vnd_per_usd: float = 25_400.0,
    capex_vnd: float = 278_000_000.0,
    unit_cost_per_1k_queries_usd: float = 1.3994,
    infra_monthly_usd: float = 150.0,
    sre_fte: float = 0.15,
    sre_fully_loaded_monthly_usd: float = 1_824.4,
) -> dict[str, float | int]:
    """Full-Loaded TCO & Year-1 ROI Calculator (separating direct infra/API vs SRE/Ops FTE & CapEx).

    Matches ITviec 2025-2026 VN engineering blended cost (46.34M VND/mo = $1,824/mo, 263,270 VND/hr),
    FPT Token Factory standard list prices (no 50% promo), and 2026 SaaS ($20 / $40 seat) benchmarks.
    """
    monthly_queries = seats * queries_per_engineer_month
    api_monthly_usd = (monthly_queries / 1000.0) * unit_cost_per_1k_queries_usd
    direct_monthly_usd = round(api_monthly_usd + infra_monthly_usd, 1)
    sre_monthly_usd = sre_fte * sre_fully_loaded_monthly_usd
    full_loaded_monthly_usd = round(direct_monthly_usd + sre_monthly_usd, 1)

    saas_20_monthly = seats * 20.0
    saas_40_monthly = seats * 40.0
    tco_savings_vs_20_pct = round(((saas_20_monthly - full_loaded_monthly_usd) / saas_20_monthly) * 100.0, 1)
    tco_savings_vs_40_pct = round(((saas_40_monthly - full_loaded_monthly_usd) / saas_40_monthly) * 100.0, 1)

    annual_hours_saved = round(seats * hours_saved_per_sprint * sprints_per_year, 1)
    productivity_value_vnd = annual_hours_saved * fully_loaded_hourly_vnd
    annual_opex_vnd = full_loaded_monthly_usd * 12.0 * fx_vnd_per_usd
    net_benefit_year1_vnd = productivity_value_vnd - annual_opex_vnd - capex_vnd
    total_year1_cost_vnd = annual_opex_vnd + capex_vnd
    roi_year1_pct = round((net_benefit_year1_vnd / total_year1_cost_vnd) * 100.0, 1)
    monthly_gross_gain_vnd = (productivity_value_vnd - annual_opex_vnd) / 12.0
    payback_months = round(capex_vnd / monthly_gross_gain_vnd, 1) if monthly_gross_gain_vnd > 0 else 999.0

    return {
        "seats": seats,
        "monthly_queries": monthly_queries,
        "saas_20_monthly_usd": round(saas_20_monthly, 1),
        "saas_40_monthly_usd": round(saas_40_monthly, 1),
        "direct_monthly_usd": direct_monthly_usd,
        "full_loaded_monthly_usd": full_loaded_monthly_usd,
        "tco_savings_vs_20_pct": tco_savings_vs_20_pct,
        "tco_savings_vs_40_pct": tco_savings_vs_40_pct,
        "annual_hours_saved": annual_hours_saved,
        "productivity_value_billion_vnd": round(productivity_value_vnd / 1e9, 2),
        "net_benefit_year1_billion_vnd": round(net_benefit_year1_vnd / 1e9, 2),
        "roi_year1_pct": roi_year1_pct,
        "payback_months": payback_months,
    }
