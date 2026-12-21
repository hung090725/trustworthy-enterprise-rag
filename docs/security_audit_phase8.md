# Báo cáo Kiểm định Bảo mật Xuyên suốt (Security Audit — Phase 8+)

> **Lưu ý tuân thủ chuẩn**: Tài liệu đối chiếu kỹ thuật với OWASP ASVS, OWASP API Security Top 10, OWASP Top 10 for LLM Applications và NIST AI RMF; **không tự tuyên bố đạt chứng nhận chính thức**.

## 1. Các phát hiện P0 / P1 / P2 đã xử lý & xác minh

| Mã | Mức độ | Phát hiện | Khắc phục đã triển khai & kiểm chứng |
|---|---|---|---|
| **4.1** | **Critical (P0)** | Các endpoint `/upload`, `/file`, `/text`, `/documents` chưa bắt buộc xác thực & `/upload` tự tạo `Tenant` từ `tenant_slug` client gửi | Bắt buộc `Depends(resolve_request_user)` + `_enforce_ingestion_write_policy()` (chặn anonymous `401`, chặn `viewer`/`auditor` `403`, chặn upload `confidential`/`restricted` chéo phòng ban `403`); lấy `tenant_id` từ JWT khi `AUTH_ENABLED=true`, chặn cross-tenant `403`; bỏ auto-create tenant (tách sang `POST /api/v1/admin/organizations` cho `super_admin`). Test: `test_anonymous_unauthorized_and_cross_tenant_ingestion_blocked`. |
| **4.2** | **Critical (P0)** | Các bảng lõi từ `0001` chưa có RLS, thiếu `FORCE ROW LEVEL SECURITY`, và owner Neon (`neondb_owner`) có `rolbypassrls=True` | Tạo `0005_complete_rls_and_force.py` (`FORCE ROW LEVEL SECURITY` + policy `USING`/`WITH CHECK` trên tổng **22 bảng**) và `0006_rag_app_user_nobypassrls.py` (role `rag_app_user` `NOBYPASSRLS`); `set_tenant_context()` chuyển `SET LOCAL ROLE rag_app_user` và `reset_tenant_context()` thực thi `RESET ROLE`. Kiểm chứng trực tiếp Neon: `OTHER_TENANT(docs=0, chunks=0)` vs `OWN_TENANT(docs=5, chunks=24)`. |
| **4.3** | **High (P1)** | `/health/ready` trả `ready` ngay cả khi thiếu `DATABASE_URL` | Sửa `main.py`: `staging`/`production` trả **`503 not_ready`** nếu thiếu DB/pgvector; `development`/`testing` không có DB trả **`200 demo_ready`**. |
| **4.4** | **High (P1)** | CI cho phép bỏ qua lỗ hổng (`pip-audit ... \|\| true` và Trivy `exit-code: "0"`) | Gỡ `\|\| true`, đặt `exit-code: "1"` trên Trivy `CRITICAL,HIGH`, bổ sung `.trivyignore` theo quy trình phê duyệt có ngày hết hạn. |
| **4.5** | **Medium (P2)** | Chi phí embedding gán `0.0` tĩnh | Tách `api_cost_usd` + `infra_cost_usd` theo provider, model version, `workload_type`, và env overrides trong `app/ai/embedding_service.py`. |
| **4.6** | **Medium (P2)** | CORS thiếu `DELETE` | Cập nhật `allow_methods=["GET", "POST", "DELETE", "OPTIONS"]` trong `main.py` kèm test preflight `OPTIONS`. |

## 2. Tổng hợp kiểm soát bảo mật theo tầng

- **Authentication**: `scrypt` + random 16B salt, Access & Refresh JWT (`jti`, `iss`, `aud`, `exp`), `rotate_refresh_token()`, `TokenRevocationStore`, `SessionRegistry`, `PasswordResetStore`, `LoginProtectionGuard` (khóa sau 5 lần sai).
- **Authorization & Multi-tenancy**: RBAC 6+ roles, `can_access_document()` fail-closed, PostgreSQL RLS + `FORCE` + `rag_app_user` (`NOBYPASSRLS`), `reset_tenant_context()` trên pool.
- **Upload, API & LLM Security**: Streaming 64KB (`413`), magic-byte & zip-bomb/zip-slip guard, `sanitize_filename()`, `_resolve_safe_document_path()`, `validate_external_url()` (SSRF), `<untrusted_document_evidence>`, `contains_prompt_injection()`, `redact_sensitive_output()`, `mask_pii()`, `CSP`/`X-Frame-Options`/`no-store`.
