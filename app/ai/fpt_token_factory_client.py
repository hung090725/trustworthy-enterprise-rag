"""Native FPT AI Factory / Token Factory OpenAI-compatible client with Data Residency Lock.

Connects directly to:
- Serverless Inference: https://token-api.fpt.ai/v1
- FPT AI Marketplace:   https://mkp-api.fptcloud.com/v1

Supports Vietnam (VN:DeepSeek-V4.1-Flash) and Tokyo, Japan (DeepSeek-V4.1-Flash-1214) residency
endpoints, prompt prefix caching discounts, and Alibaba:Qwen3.7-Text-Embedding (1024d halfvec).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import httpx

from app.ai.openai_compatible_client import OpenAICompatibleClient
from app.core.exceptions import AuthorizationError

FPT_SERVERLESS_BASE_URL = "https://token-api.fpt.ai/v1"
FPT_MARKETPLACE_BASE_URL = "https://mkp-api.fptcloud.com/v1"

ResidencyPolicy = Literal["VN_LAW_91_2025", "JP_ODC", "AIR_GAPPED", "GLOBAL"]


@dataclass(frozen=True)
class FptModelCatalogEntry:
    model_id: str
    region: str  # VN | JP_TOKYO | LOCAL
    endpoint_url: str
    context_window: int
    input_per_1m_usd: float
    cached_input_per_1m_usd: float
    output_per_1m_usd: float
    supports_vision: bool = False
    is_embedding: bool = False


FPT_TOKEN_FACTORY_MODELS: dict[str, FptModelCatalogEntry] = {
    "VN:DeepSeek-V4.1-Flash": FptModelCatalogEntry(
        model_id="VN:DeepSeek-V4.1-Flash",
        region="VN",
        endpoint_url=FPT_SERVERLESS_BASE_URL,
        context_window=1_000_000,
        input_per_1m_usd=0.28,
        cached_input_per_1m_usd=0.003,
        output_per_1m_usd=1.20,
        supports_vision=True,
    ),
    "DeepSeek-V4.1-Flash-1214": FptModelCatalogEntry(
        model_id="DeepSeek-V4.1-Flash-1214",
        region="JP_TOKYO",
        endpoint_url=FPT_MARKETPLACE_BASE_URL,
        context_window=1_000_000,
        input_per_1m_usd=0.28,
        cached_input_per_1m_usd=0.003,
        output_per_1m_usd=1.20,
        supports_vision=True,
    ),
    "gpt-oss-120b": FptModelCatalogEntry(
        model_id="gpt-oss-120b",
        region="VN",
        endpoint_url=FPT_MARKETPLACE_BASE_URL,
        context_window=131_072,
        input_per_1m_usd=0.143,
        cached_input_per_1m_usd=0.03,
        output_per_1m_usd=0.605,
    ),
    "MiniMax-M4": FptModelCatalogEntry(
        model_id="MiniMax-M4",
        region="VN",
        endpoint_url=FPT_MARKETPLACE_BASE_URL,
        context_window=262_144,
        input_per_1m_usd=0.80,
        cached_input_per_1m_usd=0.05,
        output_per_1m_usd=3.10,
    ),
    "Alibaba:Qwen3.7-Text-Embedding": FptModelCatalogEntry(
        model_id="Alibaba:Qwen3.7-Text-Embedding",
        region="VN",
        endpoint_url=FPT_SERVERLESS_BASE_URL,
        context_window=131_100,
        input_per_1m_usd=0.07,
        cached_input_per_1m_usd=0.07,
        output_per_1m_usd=0.0,
        is_embedding=True,
    ),
}


def enforce_data_residency(residency_policy: ResidencyPolicy, target_region: str) -> None:
    """Fail-closed Compliance Policy Lock preventing cross-border data egress."""
    region = target_region.strip().upper()
    if residency_policy == "AIR_GAPPED" and region != "LOCAL":
        raise AuthorizationError(
            f"Data Residency Lock (AIR_GAPPED): External endpoint region '{region}' is strictly forbidden."
        )
    if residency_policy == "VN_LAW_91_2025" and region not in {"VN", "LOCAL"}:
        raise AuthorizationError(
            f"Data Residency Lock (VN_LAW_91_2025): Region '{region}' violates Vietnam data sovereignty."
        )
    if residency_policy == "JP_ODC" and region not in {"JP_TOKYO", "LOCAL"}:
        raise AuthorizationError(
            f"Data Residency Lock (JP_ODC): Region '{region}' violates Japan ODC Tokyo residency."
        )


class FptTokenFactoryClient(OpenAICompatibleClient):
    """Native FPT AI Factory / Token Factory client enforcing region residency & prompt caching."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        llm_model: str = "VN:DeepSeek-V4.1-Flash",
        embedding_model: str = "Alibaba:Qwen3.7-Text-Embedding",
        residency_policy: ResidencyPolicy = "VN_LAW_91_2025",
        base_url: str | None = None,
        expected_dimension: int | None = 1024,
        http_client: httpx.Client | None = None,
    ) -> None:
        entry = FPT_TOKEN_FACTORY_MODELS.get(llm_model)
        target_region = entry.region if entry else "VN"
        enforce_data_residency(residency_policy, target_region)
        resolved_base = base_url or (entry.endpoint_url if entry else FPT_SERVERLESS_BASE_URL)
        self.residency_policy: ResidencyPolicy = residency_policy
        self.region: str = target_region
        super().__init__(
            base_url=resolved_base,
            api_key=api_key,
            embedding_model=embedding_model,
            llm_model=llm_model,
            expected_dimension=expected_dimension,
            http_client=http_client,
        )
