# Threat Model & Security Verification Pack (STRIDE · OWASP LLM 2025 · OWASP MCP Top 10)

## 1. Trust Boundaries (5 Cổng Fail-Closed)
1. **Gate 1 — Identity & DLP**: JWT / OIDC SSO / SCIM 2.0 + Proxy DLP (`VN CCCD`, `JP My Number Mod-11`, `API Keys/PEM`) trước khi dữ liệu ra ngoài.
2. **Gate 2 — Data Boundary**: `set_config('app.current_tenant_id', ..., true)` + `FORCE RLS` + Early-Binding ACL GIN + Read-Only SQL (`rag_readonly_user`).
3. **Gate 3 — Evidence Check**: `<untrusted_document_evidence>` + NLI Claim Verification (`HHEM-2.1-Open`) + Calibrated Abstention.
4. **Gate 4 — MCP Guard**: OAuth 2.1 + PKCE, No Token Passthrough, SHA-256 Anti-Rug-Pull Pinning, Allow/Ask/Deny, Egress Allowlist & SSRF IP Block.
5. **Gate 5 — Human Loop & Audit**: LangGraph `human_review` tách nút + `If-Match` ETag + Tamper-Evident SHA-256 Audit Chain neo WORM.

---

## 2. Bảng Ánh xạ Biện pháp Kiểm soát tới Bộ Kiểm thử Tự động (`tests/`)

| Chuẩn Bảo mật | Mối đe dọa / Hạng mục | Tệp Kiểm thử Tự động Chứng minh (`VERIFIED`) |
| :--- | :--- | :--- |
| **OWASP LLM01** | Prompt Injection (Direct, Base64, Zero-Width, Delimiter, Hidden HTML) | `tests/test_rag_4layer_sql_hitl_cache_guardrails.py`, `tests/test_ingestion_enterprise_aisvs.py` |
| **OWASP LLM02** | Sensitive Information Disclosure (PII VN/JP, API Keys, Cross-Tenant) | `tests/test_ai_sovereignty_and_core_compliance.py`, `tests/test_4_fpt_demo_scenarios.py` |
| **OWASP LLM03** | Supply Chain (OSPO OCR License, Syft CycloneDX 1.6, Trivy, Cosign) | `tests/test_ingestion_enterprise_aisvs.py`, `tests/test_enterprise_devsecops_sdk_and_helm.py` |
| **OWASP LLM05** | Improper Output Handling (XSS, SSRF, Text-to-SQL Injection) | `tests/test_rag_4layer_sql_hitl_cache_guardrails.py` |
| **OWASP LLM06** | Excessive Agency (HITL Node Separation, `If-Match`, Idempotency) | `tests/test_rag_4layer_sql_hitl_cache_guardrails.py` |
| **OWASP LLM07** | System Prompt Leakage | `tests/test_rag_4layer_sql_hitl_cache_guardrails.py` |
| **OWASP LLM08** | Vector & Embedding Weaknesses (RLS Starvation, Adversarial Hub, Canary) | `tests/test_db_hyper_scale_migrations.py`, `tests/test_retrieval_enterprise_hardening.py` |
| **OWASP LLM09** | Misinformation / Hallucination (NLI Verifier, Calibrated Abstention) | `tests/test_rag_nli_and_temporal.py`, `tests/test_release_gates_6_pillars.py` |
| **OWASP LLM10** | Unbounded Consumption (Hard Spend Cap, Thinking Tokens, Rate Limit) | `tests/test_ai_sovereignty_and_core_compliance.py` |
| **OWASP MCP01–10** | Token Passthrough, DCR, Rug Pull, Shadow MCP, Egress SSRF, SIEM | `tests/test_mcp_owasp_top10.py`, `tests/test_hardening_deep_modules.py` |
