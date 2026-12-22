# C4 Architecture Blueprint — Trustworthy Enterprise Knowledge AI Platform

Bộ 3 sơ đồ kiến trúc chuẩn **Simon Brown C4 Model** (Level 1 System Context → Level 2 Container → Level 3 Component cho 3 vùng rủi ro cao nhất).

---

## Level 1: System Context (Dành cho PM / BU Lead / Khách hàng)

```mermaid
flowchart LR
    U["FPT ODC / Enterprise Users (Dev, QA, BrSE, PM, Admin)"] -->|"HTTPS / JWT / OIDC SSO"| P["Trustworthy Enterprise Knowledge AI Platform"]
    IDE["VS Code / Cursor / AI Agents"] -->|"Streamable HTTP MCP + OAuth 2.1"| P
    CHAT["Microsoft Teams & Zalo OA"] -->|"Adaptive Cards / ZNS Webhook"| P
    P -->|"VN / Tokyo Residency API"| FPT["FPT AI Token Factory"]
    P -->|"Air-Gapped Local Inference"| OLL["Local Ollama / vLLM"]
    P -->|"3-Plane Sync + Default-Closed ACL"| SRC["Confluence / Jira / SharePoint / GitLab"]
```

---

## Level 2: Container Architecture

```mermaid
flowchart TD
    SPA["React + TypeScript SPA & Shadow DOM Widget"] --> API["FastAPI Gateway (app/api, main.py)"]
    API --> PGB["PgBouncer (Transaction Pooler)"]
    PGB --> PG["PostgreSQL 17/18 + pgvector halfvec + FORCE RLS"]
    API --> REDIS["Valkey / Redis (ACL Cache, Rate Limit, Broker)"]
    REDIS --> CEL["Celery Workers (5 Queues + q_dlq 14d)"]
    CEL --> PG
    CEL --> MINIO["MinIO / S3 (Uploads & WORM Audit Anchor)"]
    API --> VAULT["KMS / Vault (Envelope Encryption & Crypto-Shredding)"]
    API --> LLM["FPT Token Factory (VN/JP) or Local Ollama"]
    API --> OTEL["OTel Collector -> Prometheus + Grafana + Langfuse"]
```

---

## Level 3: Component Focus — 3 Vùng Rủi ro Cao nhất

### 3.1 Data Boundary & Tenant Isolation
- `app/db/session.py`: Transaction-local `set_config('app.current_tenant_id', ..., true)` + `set_config('app.current_acl_groups', ..., true)` + `SET LOCAL ROLE rag_app_user` / `rag_readonly_user` (`NOBYPASSRLS`).
- `app/retrieval/hybrid.py`: Early-Binding ACL GIN pre-filter (`acl_principals && CAST(:acl_principals AS text[])`) trước xếp hạng Vector & FTS.
- `app/rag/text_to_sql.py`: 4-Layer Zero-Lie Sandbox (Semantic Metrics + Role Schema Pruning → AST/Allowlist + `LIMIT 1000` → `EXPLAIN` Cost Gate → `rag_readonly_user`).

### 3.2 Evidence Verification & Guardrails
- `app/rag/guardrails.py`: Cô lập dữ liệu không tin cậy (`<untrusted_document_evidence>`), chặn Prompt Injection, XSS/SSRF (LLM05), rò rỉ System Prompt (LLM07).
- `app/rag/evidence_first.py`: Sinh JSON theo từng claim → NLI Verifier (`HHEM-2.1-Open` / `MiniCheck`) → Calibrated Abstention theo ngưỡng miền (`0.85` legal/finance).
- `app/rag/temporal.py`: Lọc hiệu lực `VERSIONED_POLICY` / `TIME_BOUNDED_EVENT` tại `as_of_date` + sinh bảng Version Diff.

### 3.3 Hardened MCP Server (`OWASP MCP01–MCP10`)
- `app/mcp/security.py` & `app/mcp/routes.py`: OAuth 2.1 + PKCE, tắt DCR, kiểm tra `aud`, cấm Token Passthrough, SHA-256 Descriptor Pinning (`name + description + inputSchema + annotations`) chống Rug Pull, Action Policy (`Allow / Ask / Deny`), Egress Allowlist + SSRF Guard, Cosign + SBOM Internal Registry, SIEM Alerts.
