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
