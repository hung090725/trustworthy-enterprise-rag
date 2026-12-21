# Threat Model (STRIDE & OWASP LLM Top 10)

| Mối đe dọa | Bề mặt tấn công | Biện pháp giảm thiểu đã triển khai | Kiểm chứng |
|---|---|---|---|
| **Spoofing / Brute-force** | `/api/v1/auth/login`, JWT giả mạo | `scrypt` + salt ngẫu nhiên, `LoginProtectionGuard` khóa sau 5 lần sai, JWT ký `HS256` kiểm tra `iss`/`aud`/`exp`/`jti` | `tests/test_phase7_8_security_and_grounded.py` |
| **Token Replay / Session Hijack** | Dùng lại Refresh/Access token sau logout | `rotate_refresh_token()` thu hồi ngay token cũ; `TokenRevocationStore` chặn `jti` đã thu hồi | `test_access_refresh_rotation_and_revocation_replay_block` |
| **Cross-Tenant / IDOR / BOLA** | Truy vấn hoặc xóa tài liệu tenant/phòng ban khác | `can_access_document()` lọc trước khi ranking + PostgreSQL RLS + `reset_tenant_context()` trên connection pool | `test_repository.py`, `test_phase5_6_embedding_retrieval.py` |
| **Path Traversal & Malicious Upload** | `../../.env`, file `.exe` đổi đuôi `.txt`, zip-bomb `.docx`/`.xlsx`, upload quá 5 MB | `_resolve_safe_document_path()`, streaming 64KB (`413`), `verify_file_signature()`, `check_zip_archive_safety()`, `sanitize_filename()` | `test_api.py`, `test_phase4_ingestion.py` |
| **Direct & Indirect Prompt Injection** | Câu hỏi hoặc tài liệu chứa lệnh chiếm quyền system prompt | `contains_prompt_injection()`, `sanitize_untrusted_evidence()`, bọc `<untrusted_document_evidence>` | `test_indirect_and_direct_prompt_injection_and_output_redaction` |
| **Hallucination & Citation Manipulation** | LLM tự bịa `evidence_id` hoặc trích dẫn sai | `verify_claims_against_evidence()` xác minh khớp nguyên văn + vị trí ký tự thực | `test_citation_manipulation_rejected_by_backend` |
| **Sensitive Data Exposure & SSRF** | Lộ API key, DB URL, JWT, PII trong log/output; fetch IP nội bộ | `PiiRedactingJsonFormatter`, `redact_sensitive_output()`, `mask_pii()`, `validate_external_url()` | `test_phase7_8_security_and_grounded.py`, `test_phase11_12_observability_and_ui.py` |
