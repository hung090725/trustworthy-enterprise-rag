# Báo cáo Kiểm định Bảo mật & Tạo câu trả lời có kiểm chứng (Giai đoạn 7 & 8)

> **Lưu ý tuân thủ chuẩn**: Tài liệu này đối chiếu kiến trúc hệ thống với các hướng dẫn kỹ thuật của **OWASP ASVS**, **OWASP API Security Top 10**, **OWASP Top 10 for LLM Applications** và **NIST AI RMF** làm cơ sở thiết kế và kiểm thử; **không tự tuyên bố đạt chứng nhận chính thức** từ các tổ chức này.

## 1. Grounded Generation & Chống Hallucination (Giai đoạn 7)

- **Pipeline chuẩn**: `User Query → Authentication → Authorization → Query Processing → Retrieval → Reranking → Context Validation (PI Sanitization) → LLM Generation → Citation Validation → Evidence Verification (Contradiction & Provenance) → Final Response`.
- **Citation Provenance**: Mỗi `CitationVerification` gắn đầy đủ `document_id`, `document_version_id`, `evidence_id` (chunk_id), `source_file`, `source_location`, `start_position`, `end_position`, `quote`, `evidence_type` (`direct_evidence`).
- **Chống Hallucination**:
  - Xác minh trích dẫn nguyên văn (`_find_quote_span`) + chặn citation ngoài context (`cited_evidence_not_in_authorized_context`).
  - Phát hiện mâu thuẫn số liệu đa nguồn (`detect_evidence_contradictions`) và gắn cờ `has_contradiction`.
  - Cơ chế từ chối (`insufficient_evidence`) khi không có bằng chứng hoặc phát hiện Prompt Injection.
  - 5 chỉ số độc lập (`app/evaluation/groundedness.py`): `citation_correctness`, `citation_completeness`, `faithfulness`, `answer_relevance`, `answer_correctness` (không phụ thuộc 1 điểm LLM-as-a-judge duy nhất).

## 2. Kiểm định Bảo mật Xuyên suốt (Giai đoạn 8)

| Nhóm kiểm soát | Biện pháp đã triển khai & kiểm chứng | Tệp nguồn |
|---|---|---|
| **Authentication** | `scrypt` + random 16B salt + `hmac.compare_digest`; Access & Refresh JWT (`jti`, `iss`, `aud`, `exp`); Refresh rotation (`rotate_refresh_token`) + `TokenRevocationStore`; Brute-force `LoginProtectionGuard` (khóa sau 5 lần sai) | `app/core/security.py`, `app/api/auth_routes.py` |
| **Authorization (RBAC/ABAC)** | 5+ vai trò (`super_admin`, `org_admin`, `department_manager`, `employee`, `viewer` + legacy `admin`/`editor`/`auditor`); fail-closed `can_access_document()` kiểm tra tại backend trước mọi retrieval/LLM | `app/core/security.py`, `app/retrieval/hybrid.py` |
| **Multi-tenancy & DB** | Ranh giới `tenant_id` bắt buộc; PostgreSQL RLS (`0001`–`0003`); `reset_tenant_context()` trong `get_db()` `finally:` chống rò rỉ context qua connection pool; parameterized SQL (`text(...)`) | `app/db/session.py`, `app/db/repository.py` |
| **Upload & API Security** | Streaming 64KB + 413; magic-byte & zip-bomb guard; `sanitize_filename()`; `_resolve_safe_document_path()`; CSP, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Cache-Control: no-store`, Global 10MB limit, CORS tắt wildcard | `app/ingestion/security_scan.py`, `app/api/routes.py`, `main.py` |
| **LLM Security** | Xem tài liệu là `<untrusted_document_evidence>`; `contains_prompt_injection()` + `sanitize_untrusted_evidence()`; `redact_sensitive_output()` lọc `AIza...`, `Bearer ...`, `postgresql://...` | `app/rag/evidence_first.py` |
| **Secrets & Data Protection** | `.env` nằm trong `.gitignore`; `.env.example` chỉ chứa mẫu rỗng; fail-fast config validation; tài liệu hóa **Rotation / Least-Privilege DB / Retention / Incident Response** bên dưới | `app/core/config.py`, `.gitignore` |

## 3. Quy trình Vận hành Bảo mật (Secrets Rotation, DB Least-Privilege & Incident Response)

1. **Secrets Rotation**:
   - `JWT_SECRET_KEY`: xoay vòng định kỳ 90 ngày (tạo chuỗi ngẫu nhiên >= 32 bytes), thu hồi refresh token cũ.
   - `GEMINI_API_KEY` & `DATABASE_URL`: xoay vòng ngay nếu nghi ngờ lộ; cập nhật `.env` trên máy chủ và khởi động lại worker.
2. **PostgreSQL Least-Privilege & TLS**:
   - Tài khoản runtime của ứng dụng chỉ cấp `SELECT, INSERT, UPDATE, DELETE` trên schema ứng dụng (không dùng `postgres` superuser); kết nối cloud dùng `sslmode=require`.
3. **Data Retention & Incident Response**:
   - Hỗ trợ soft-delete (`deleted_at`) và xóa vĩnh viễn theo `tenant_id`; khi phát hiện sự cố bảo mật, thu hồi token (`POST /api/v1/auth/logout`), kiểm tra bảng `audit_logs` theo `request_id` và xoay vòng khóa.
