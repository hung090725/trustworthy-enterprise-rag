# Security Audit (Phase 1)

**Dự án:** Trustworthy Enterprise Knowledge AI Platform  
**Chuẩn tham chiếu:** OWASP ASVS, OWASP API Security Top 10, OWASP Top 10 for LLM Applications, NIST AI RMF *(tham chiếu thiết kế, không tự tuyên bố chứng nhận)*.

## 1. Bảng kiểm tra bảo mật theo thành phần

| Hạng mục | Trạng thái | Chi tiết triển khai thực tế | Tham chiếu code |
|---|---|---|---|
| Password Hashing & Validation | VERIFIED | `scrypt` salt ngẫu nhiên 16 byte, kiểm tra độ dài tối thiểu khi đăng ký | `app/core/security.py` |
| JWT Access & Refresh Token | VERIFIED | HS256 JWT có `exp`, `jti`, `token_type`, refresh rotation & `TokenRevocationStore` | `app/core/security.py`, `app/api/auth_routes.py` |
| Login Rate Limit & Lockout | VERIFIED | `LoginProtectionGuard` + `ApiRateLimiter` chống brute-force | `app/core/security.py` |
| Session & Revocation Persistence | PARTIALLY IMPLEMENTED | `TokenRevocationStore`, `SessionRegistry`, `PasswordResetStore` đang lưu in-memory RAM (mất khi restart) | `app/core/security.py`, `docs/Known_Limitations.md` |
| RBAC & Document ACL | VERIFIED | `can_access_document()`, `require_roles()`, `require_auth()`, deny-by-default khi `AUTH_ENABLED=true` | `app/core/security.py`, `app/api/admin_routes.py` |
| Ingestion Auth & Tenant Ownership | VERIFIED | `/documents`, `/file`, `/upload`, `/text` bắt buộc `resolve_request_user` + `_enforce_ingestion_write_policy()`; không tự tạo tenant khi upload | `app/api/routes.py` |
| Tenant Provisioning | VERIFIED | Chỉ `POST /api/v1/admin/organizations` với `require_roles({"super_admin"})` mới được tạo tenant mới | `app/api/admin_routes.py` |
| PostgreSQL RLS & Role Separation | VERIFIED | 22/23 bảng bật `ENABLE` + `FORCE ROW LEVEL SECURITY`; runtime dùng `SET LOCAL ROLE rag_app_user` (`NOBYPASSRLS`) và `app.current_tenant_id`; bảng `permissions` là danh mục quyền toàn cục không chứa `tenant_id` | `alembic/versions/0005_complete_rls_and_force.py`, `0006_rag_app_user_nobypassrls.py`, `app/db/session.py` |
| Upload & Parser Security | VERIFIED | Streaming chunk 64KB với `max_file_size_bytes`, MIME/extension/magic-bytes check, ZIP bomb check, sanitize filename, chặn path traversal | `app/api/routes.py`, `app/ingestion/loader.py`, `app/ingestion/security.py` |
| AI / Prompt Injection Defense | VERIFIED | Tách data khỏi system policy, lọc/phát hiện indirect prompt injection, xác minh citation trích xuất nguyên văn ở backend | `app/rag/evidence_first.py`, `app/ingestion/security.py` |
| API & HTTP Hardening | VERIFIED | Global 10MB body cap, `X-Request-ID`/`X-Correlation-ID`, `nosniff`/`DENY`/`CSP` headers, CORS `GET, POST, DELETE, OPTIONS`, không lộ stack trace cho client | `main.py` |
| CI/CD Security Gates | IMPLEMENTED | `pip-audit` và Trivy `CRITICAL,HIGH` cấu hình `exit-code: "1"` (chạy trên GitHub Actions, chưa chạy Trivy local) | `.github/workflows/ci.yml` |

## 2. Rủi ro còn tồn tại (Residual Risks)
1. **In-memory auth stores:** `TokenRevocationStore`, `SessionRegistry`, `PasswordResetStore` đang dùng bộ nhớ tiến trình; khi scale nhiều worker cần chuyển sang Redis hoặc bảng PostgreSQL.
2. **RBAC join tables:** `roles`, `permissions`, `user_roles`, `role_permissions` đã có trong schema và ORM nhưng runtime vẫn dùng `User.role` kết hợp ma trận quyền tĩnh `_ROLE_MATRIX`.
3. **Local Docker/Trivy scanning:** Chưa chạy kiểm tra container local do máy phát triển không cài Docker Desktop.
