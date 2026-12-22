"""Intelligent LLM Router: routes queries by complexity and Adaptive FinOps budget tier."""

from __future__ import annotations

from dataclasses import dataclass
import re

from app.ai.cost_accounting import finops_budget_guard
from app.core.config import settings
from app.core.pii import mask_pii

_DEEP_REASONING_RE = re.compile(
    r"\b(?:so sánh|đối chiếu|phân tích|tác động|ảnh hưởng|mâu thuẫn|rủi ro|tổng hợp|kết hợp|compare|contrast|impact|analyze|contradiction|multi-hop)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class RoutedModelDecision:
    complexity: str  # simple_lookup | standard | deep_reasoning
    selected_tier: str  # economy | standard | reasoning
    selected_model: str
    downgraded_by_finops: bool
    reason: str


def classify_query_complexity(question: str, *, source_doc_count: int = 1) -> str:
    """Lightweight heuristic complexity classifier (< 1ms) before calling any LLM."""
    clean = " ".join(question.strip().split())
    if source_doc_count >= 3 or len(clean.split()) >= 22 or _DEEP_REASONING_RE.search(clean):
        return "deep_reasoning"
    if source_doc_count <= 1 and len(clean.split()) <= 10:
        return "simple_lookup"
    return "standard"


def route_llm_tier(
    *,
    question: str,
    tenant_id: str,
    department: str | None = None,
    source_doc_count: int = 1,
    enforce_hard_cap: bool = True,
) -> RoutedModelDecision:
    """Select optimal LLM model based on query difficulty and tenant Soft/Hard FinOps cap."""
    budget = finops_budget_guard.evaluate(
        tenant_id,
        department=department,
        enforce_hard_cap=enforce_hard_cap,
    )
    complexity = classify_query_complexity(question, source_doc_count=source_doc_count)

    economy_model = "gemini-3.1-flash-lite"
    standard_model = settings.gemini_llm_model
    reasoning_model = "gemini-4-helium"

    if budget.auto_downgrade:
        return RoutedModelDecision(
            complexity=complexity,
            selected_tier="economy",
            selected_model=economy_model,
            downgraded_by_finops=True,
            reason=budget.warning_message or "Auto-downgraded at 80% Soft FinOps cap.",
        )

    if complexity == "simple_lookup":
        return RoutedModelDecision(
            complexity=complexity,
            selected_tier="economy",
            selected_model=economy_model,
            downgraded_by_finops=False,
            reason="Simple single-doc lookup routed to fast/economy tier.",
        )
    if complexity == "deep_reasoning":
        return RoutedModelDecision(
            complexity=complexity,
            selected_tier="reasoning",
            selected_model=reasoning_model,
            downgraded_by_finops=False,
            reason="Multi-doc/comparison query routed to deep-reasoning tier.",
        )
    return RoutedModelDecision(
        complexity=complexity,
        selected_tier="standard",
        selected_model=standard_model,
        downgraded_by_finops=False,
        reason="Balanced enterprise query routed to standard model.",
    )


@dataclass(frozen=True)
class FourTierRouteDecision:
    """4-Tier LLM Routing Decision aligned with Dec 2026 pricing (Gemini 2.5 retired)."""

    tier: int  # 0 (Cache) | 1 (Local Ollama PII) | 2 (Cost-Optimized Cloud) | 3 (Frontier Reasoning)
    tier_label: str
    provider: str
    model: str
    cost_in_per_1m_usd: float
    cost_out_per_1m_usd: float
    pii_detected: bool
    reason: str

    def to_dict(self) -> dict[str, object]:
        return {
            "tier": self.tier,
            "tier_label": self.tier_label,
            "provider": self.provider,
            "model": self.model,
            "cost_in_per_1m_usd": self.cost_in_per_1m_usd,
            "cost_out_per_1m_usd": self.cost_out_per_1m_usd,
            "pii_detected": self.pii_detected,
            "reason": self.reason,
        }


def route_llm_4tier(
    question: str,
    *,
    cache_hit: bool = False,
    prefer_local: bool = False,
    source_doc_count: int = 1,
) -> FourTierRouteDecision:
    """Route queries across 4 tiers: 0=Semantic Cache, 1=Local Ollama Qwen 3.5 (PII), 2=Low-Cost Cloud, 3=Frontier."""
    pii_found = mask_pii(question) != question

    if cache_hit:
        return FourTierRouteDecision(
            tier=0,
            tier_label="Tầng 0 · Semantic Cache",
            provider="Redis / In-Memory Semantic Cache",
            model="semantic-cache-hit",
            cost_in_per_1m_usd=0.0,
            cost_out_per_1m_usd=0.0,
            pii_detected=pii_found,
            reason="Khớp bộ đệm ngữ nghĩa ($0 API, độ trễ < 50ms).",
        )

    if prefer_local or pii_found or len(question.strip()) < 24:
        return FourTierRouteDecision(
            tier=1,
            tier_label="Tầng 1 · Ollama Qwen 3.5 Cục bộ",
            provider="Ollama Local (Zero Cloud Egress)",
            model="qwen3.5:4b / qwen3.5:9b",
            cost_in_per_1m_usd=0.0,
            cost_out_per_1m_usd=0.0,
            pii_detected=pii_found,
            reason=(
                "Phát hiện PII nhạy cảm (CCCD/SĐT/MST/STK) -> Khóa xử lý 100% cục bộ bằng Qwen 3.5 ($0 API)."
                if pii_found
                else "Truy vấn ngắn / chế độ ưu tiên cục bộ -> Xử lý bằng Ollama Qwen 3.5 ($0 API)."
            ),
        )

    complexity = classify_query_complexity(question, source_doc_count=source_doc_count)
    if complexity == "deep_reasoning" or len(question.strip()) > 220:
        return FourTierRouteDecision(
            tier=3,
            tier_label="Tầng 3 · Frontier Reasoning (~10%)",
            provider="Google Gemini 4 / OpenAI Frontier (12/2026)",
            model="gemini-4-helium (hoặc gpt-5.4)",
            cost_in_per_1m_usd=1.50,
            cost_out_per_1m_usd=7.50,
            pii_detected=False,
            reason="Truy vấn so sánh điều khoản / suy luận đa tài liệu phức tạp -> Định tuyến Tầng 3.",
        )

    return FourTierRouteDecision(
        tier=2,
        tier_label="Tầng 2 · Cloud Tiết kiệm (60–70%)",
        provider="Cost-Optimized Cloud (12/2026)",
        model="gemini-3.1-flash-lite / gpt-5-nano / deepseek-v4-flash",
        cost_in_per_1m_usd=0.05,
        cost_out_per_1m_usd=0.40,
        pii_detected=False,
        reason="Truy vấn tra cứu RAG tiêu chuẩn không chứa PII -> Định tuyến Tầng 2 tối ưu >80% chi phí.",
    )


class FallbackResilientLLM:
    """Multi-provider LLM wrapper with automatic failover on 429 / 503 / CircuitOpen errors."""

    def __init__(self, providers: list[tuple[str, object]]) -> None:
        if not providers:
            raise ValueError("FallbackResilientLLM requires at least one provider.")
        self._providers = providers
        self.last_used_provider: str = providers[0][0]
        self.fallback_events: int = 0
        self.llm_model: str = getattr(providers[0][1], "llm_model", providers[0][0])

    def generate(
        self,
        prompt: str,
        *,
        system: str = "",
        temperature: float = 0.1,
        json_mode: bool = False,
    ) -> str:
        last_exc: Exception | None = None
        for idx, (name, client) in enumerate(self._providers):
            try:
                out = client.generate(prompt, system=system, temperature=temperature, json_mode=json_mode)
                self.last_used_provider = name
                self.llm_model = getattr(client, "llm_model", name)
                if idx > 0:
                    self.fallback_events += 1
                return out
            except Exception as exc:
                last_exc = exc
                continue
        raise RuntimeError(f"All LLM providers in fallback chain failed: {last_exc}") from last_exc
