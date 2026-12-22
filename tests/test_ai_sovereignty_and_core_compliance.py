"""Tests for FPT Token Factory Sovereignty Router, Prefix Caching/Batch API, FinOps Thinking Tokens,
Crypto-Shredding (Art. 14 Law 91/2025), VN CCCD + JP My Number Mod-11, WORM Audit + ISO 42001 SoA/DPIA Form 10, & SCIM 2.0."""

from __future__ import annotations

import json

import pytest

from app.ai.batching import build_batch_api_jsonl_requests, build_prefix_cache_optimized_messages
from app.ai.cost_accounting import ProjectFinOpsChargebackLedger, calculate_metered_cost_with_thinking
from app.ai.fpt_token_factory_client import (
    FPT_MARKETPLACE_BASE_URL,
    FPT_SERVERLESS_BASE_URL,
    FptTokenFactoryClient,
    enforce_data_residency,
)
from app.ai.llm_router import route_with_sovereignty_policy
from app.core.audit_chain import TamperEvidentAuditChain
from app.core.encryption import EncryptionError, TenantKeyManager
from app.core.exceptions import AuthorizationError
from app.core.pii import is_valid_jp_my_number, is_valid_vn_cccd, mask_pii
from app.core.sso import Scim2DirectorySync


def test_fpt_token_factory_sovereignty_lock_and_4tier_routing():
    # VN Law 91/2025 allows VN endpoint, blocks Tokyo endpoint
    vn_client = FptTokenFactoryClient(api_key="fpt_key", llm_model="VN:DeepSeek-V4.1-Flash", residency_policy="VN_LAW_91_2025")
    assert vn_client.base_url == FPT_SERVERLESS_BASE_URL
    with pytest.raises(AuthorizationError):
        FptTokenFactoryClient(api_key="fpt_key", llm_model="DeepSeek-V4.1-Flash-1214", residency_policy="VN_LAW_91_2025")

    # JP ODC locks to Tokyo endpoint
    jp_client = FptTokenFactoryClient(api_key="fpt_key", llm_model="DeepSeek-V4.1-Flash-1214", residency_policy="JP_ODC")
    assert jp_client.base_url == FPT_MARKETPLACE_BASE_URL
    with pytest.raises(AuthorizationError):
        enforce_data_residency("AIR_GAPPED", "VN")

    assert route_with_sovereignty_policy("Phép năm?", residency_policy="AIR_GAPPED").tier == 1
    assert route_with_sovereignty_policy("Phép năm?", residency_policy="JP_ODC").model == "DeepSeek-V4.1-Flash-1214"
    assert route_with_sovereignty_policy("Phép năm?", residency_policy="VN_LAW_91_2025").model == "VN:DeepSeek-V4.1-Flash"


def test_prefix_caching_batch_api_and_finops_thinking_tokens_chargeback():
    msgs = build_prefix_cache_optimized_messages(
        static_system_prompt="System rules",
        static_citation_schema='{"claims": []}',
        dynamic_evidence="Doc chunk 1",
        user_question="Phép năm?",
    )
    assert msgs[0]["role"] == "system" and "OUTPUT SCHEMA:" in msgs[0]["content"]

    jsonl = build_batch_api_jsonl_requests([{"custom_id": "q1", "prompt": "Tóm tắt"}], model="VN:DeepSeek-V4.1-Flash")
    parsed = json.loads(jsonl.strip())
    assert parsed["custom_id"] == "q1" and parsed["body"]["model"] == "VN:DeepSeek-V4.1-Flash"

    # Metered cost accounts for cached discount + thinking tokens
    cost = calculate_metered_cost_with_thinking(
        input_tokens=1_000_000,
        cached_tokens=800_000,
        output_tokens=100_000,
        thinking_tokens=200_000,
        embedding_tokens=100_000,
    )
    assert cost["non_cached_input_tokens"] == 200_000
    assert cost["billable_output_and_thinking_tokens"] == 300_000
    assert cost["total_cost_usd"] > 0.40

    ledger = ProjectFinOpsChargebackLedger()
    ledger.set_project_hard_cap(tenant_id="t-fpt", project_code="ODC-JP-01", hard_cap_usd=1.0)
    ledger.record_and_enforce(tenant_id="t-fpt", project_code="ODC-JP-01", user_id="u1", cost_usd=0.6)
    with pytest.raises(AuthorizationError, match="Hard Spend Cap"):
        ledger.record_and_enforce(tenant_id="t-fpt", project_code="ODC-JP-01", user_id="u1", cost_usd=0.5)
    report = ledger.export_monthly_pm_chargeback("t-fpt")
    assert report["chargeback_by_project"]["ODC-JP-01"] == 0.6


def test_crypto_shredding_vn_cccd_jp_my_number_mod11_worm_soa_and_scim2():
    km = TenantKeyManager()
    km.set_tenant_kek("t-shred", "super-strong-tenant-kek-secret")
    env = km.envelope_encrypt(tenant_id="t-shred", plaintext="Dữ liệu cá nhân nhạy cảm")
    assert km.envelope_decrypt(tenant_id="t-shred", envelope=env) == "Dữ liệu cá nhân nhạy cảm"

    shred = km.crypto_shred_tenant("t-shred")
    assert shred["shredded"] is True
    with pytest.raises(EncryptionError):
        km.envelope_decrypt(tenant_id="t-shred", envelope=env)

    # VN CCCD & JP My Number statutory Mod-11 check (123456789018: sum=201, 201%11=3, 11-3=8)
    assert is_valid_vn_cccd("001098012345") is True
    assert is_valid_vn_cccd("999098012345") is False
    assert is_valid_jp_my_number("123456789018") is True
    assert is_valid_jp_my_number("123456789019") is False
    masked = mask_pii("JP MyNumber 1234-5678-9018 AWS AKIAIOSFODNN7EXAMPLE -----BEGIN RSA PRIVATE KEY-----")
    assert "1234-5678-9018" not in masked
    assert "AKIAIOSFODNN7EXAMPLE" not in masked
    assert "BEGIN RSA PRIVATE KEY" not in masked

    # WORM Audit Anchor + ISO 42001 SoA (38 controls) + DPIA Form 10
    chain = TamperEvidentAuditChain()
    chain.append_document_access_event(
        tenant_id="t-fpt",
        actor_id="u-qa-1",
        policy_version="v2.1",
        acl_version=4,
        granted_doc_ids=["doc-1"],
        denied_doc_ids=["doc-hr-secret"],
        model_id="VN:DeepSeek-V4.1-Flash",
        data_residency_region="VN",
        nli_score=0.94,
        hitl_decision="approved",
    )
    anchor = chain.create_worm_anchor_snapshot("t-fpt")
    assert anchor["chain_valid"] is True and anchor["chain_length"] == 1
    soa = chain.export_iso42001_soa_and_dpia_form10("t-fpt")
    assert soa["iso42001_soa"]["total_controls"] == 38
    assert "Form 10" in soa["vietnam_dpia_ctia_form10"]["legal_basis"]

    # SCIM 2.0 immediate user revocation
    scim = Scim2DirectorySync()
    scim.sync_user_groups(tenant_id="t-fpt", user_id="u-ex-emp", groups=["eng"], active=True)
    assert scim.is_user_revoked(tenant_id="t-fpt", user_id="u-ex-emp") is False
    scim.sync_user_groups(tenant_id="t-fpt", user_id="u-ex-emp", groups=[], active=False)
    assert scim.is_user_revoked(tenant_id="t-fpt", user_id="u-ex-emp") is True
