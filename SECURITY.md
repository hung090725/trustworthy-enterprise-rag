# Security Policy — Trustworthy Enterprise Knowledge AI Platform

## 1. Supported Versions
| Version | Status | Security Controls |
| :--- | :--- | :--- |
| `0.5.x` (`main`) | Supported | PostgreSQL 16 FORCE RLS (`NOBYPASSRLS`), Proxy DLP (VN PII + API Keys + ODC Codes), Zero-Trust MCP Gateway (Allow/Ask/Deny + SHA-256 Pinning + SSRF Guard), Evidence-First Citation Verifier |
| `< 0.5.0` | End of Support | Upgrade to `main` |

## 2. ODC & Enterprise Data Handling Rules (Zero Exception)
1. **Never commit `.env`, API keys, database URLs, or real client documents** to Git. Local pre-commit hooks (`gitleaks`, `detect-secrets`) and CI security gates (`pip-audit`, `Trivy`) enforce secret and vulnerability blocking.
2. **Never ingest real ODC/client confidential specifications or source code** into any cloud LLM or demo environment without written PM and Information Security approval. Use synthetic fixtures (`data/mock_documents/`) or run 100% air-gapped Offline ODC mode (`AI_PROVIDER=ollama` with `qwen3.5:4b`/`qwen3.5:9b`).
3. **Defense-in-Depth**: Tenant isolation is enforced simultaneously at API JWT claims, Service RBAC/ABAC checks, SQL `WHERE tenant_id`, and PostgreSQL `FORCE ROW LEVEL SECURITY`.

## 3. Reporting a Vulnerability
- **Do NOT open public GitHub issues** for security vulnerabilities, cross-tenant bypasses, prompt injection exploits, or credential exposure.
- Report privately to the repository maintainer / Security Lead with:
  1. Affected module/endpoint and reproduction steps.
  2. Potential impact (Tenant Isolation, RBAC/ABAC, DLP, MCP Tool Poisoning, SSRF, or Dependency CVE).
  3. Suggested remediation or patch if available.
- **Target SLA**: Acknowledgement within **24 hours**; Critical (P0) patch within **48 hours**; High (P1) patch within **7 days**.
