# Threat Model (STRIDE & OWASP Top 10 / LLM Top 10)

| Mối đe dọa | Bề mặt tấn công | Biện pháp kiểm soát đã triển khai | Bằng chứng kiểm thử |
|---|---|---|---|
| **Spoofing / Brute-force** | `/api/v1/auth/login`, JWT giả mạo | `scrypt` + random salt, `LoginProtectionGuard` (lockout sau 5 lần sai), JWT kiểm tra `iss`/`aud`/`exp`/`jti` | `tests/test_phase7_8_security_and_grounded.py` |
| **Token Replay / Session Hijack** | Dùng lại Refresh/Access token sau logout | `rotate_refresh_token()` thu hồi token cũ; `TokenRevocationStore` & `SessionRegistry` | `test_access_refresh_rotation_and_revocation_replay_block` |
| **Unauthorized Ingestion & Auto-Tenant Abuse** | Gửi `/upload`, `/file`, `/text` ẩn danh hoặc tạo tenant trái phép | `Depends(resolve_request_user)` + `_enforce_ingestion_write_policy()` + bỏ auto-create tenant khi `AUTH_ENABLED=true` | `test_anonymous_unauthorized_and_cross_tenant_ingestion_blocked` |
| **Cross-Tenant / RLS Owner Bypass** | Query DB bằng role owner có `BYPASSRLS` hoặc quên `WHERE tenant_id` | `0005` (`FORCE ROW LEVEL SECURITY` trên 22 bảng) + `0006` (`rag_app_user` `NOBYPASSRLS`) + `SET LOCAL ROLE rag_app_user` + `RESET ROLE` | `scripts/verify_rls_isolation.py` (trên Neon thật) |
| **Path Traversal & Malicious Upload** | `../../.env`, `.exe` giả `.txt`, zip-bomb `.docx`/`.xlsx`, upload `> 5MB` | `_resolve_safe_document_path()`, streaming 64KB (`413`), `verify_file_signature()`, `check_zip_archive_safety()`, `sanitize_filename()` | `test_api.py`, `test_phase4_ingestion.py` |
| **Direct & Indirect Prompt Injection** | Câu hỏi hoặc tài liệu chứa chỉ thị ghi đè system prompt | `contains_prompt_injection()`, `sanitize_untrusted_evidence()`, `<untrusted_document_evidence>` | `test_indirect_and_direct_prompt_injection_and_output_redaction` |
| **Hallucination & Citation Manipulation** | LLM tự bịa `evidence_id` hoặc trích dẫn sai | `verify_claims_against_evidence()` xác minh verbatim span + `detect_evidence_contradictions()` | `test_citation_manipulation_rejected_by_backend` |
| **Sensitive Data Exposure, SSRF & Vulnerable Deps** | Lộ API key/DB URL/JWT/PII; SSRF IP nội bộ; CVE trong CI | `PiiRedactingJsonFormatter`, `redact_sensitive_output()`, `mask_pii()`, `validate_external_url()`, CI `pip-audit` + Trivy `exit-code: "1"` | `test_phase7_8_security_and_grounded.py`, `test_phase13_14_devops_and_perf.py` |
