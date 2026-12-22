"""Intelligent LLM Router: routes queries by complexity and Adaptive FinOps budget tier."""

from __future__ import annotations

from dataclasses import dataclass
import re

from app.ai.cost_accounting import finops_budget_guard
from app.core.config import settings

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

    economy_model = "gemini-2.5-flash-lite"
    standard_model = settings.gemini_llm_model
    reasoning_model = "gemini-2.5-pro"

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
