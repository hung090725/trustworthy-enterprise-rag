# Security Test Plan (Phase 1)

## 1. Phạm vi kiểm thử
Kiểm thử tự động bằng `pytest` (Mock/SQLite/TestClient) và kiểm thử thực tế trên PostgreSQL Neon (`scripts/verify_rls_isolation.py`).

## 2. Danh mục Test Case Bảo mật

| Nhóm | Kịch bản kiểm thử | File test / Script | Trạng thái |
|---|---|---|---|
| Authentication | Thiếu token, token hết hạn, token sai chữ ký, token đã revoke bị từ chối `401` | `tests/test_security_phase8.py`, `tests/test_database_engineering.py` | VERIFIED |
| Refresh & Brute Force | Refresh token rotation vô hiệu hóa token cũ; khóa tạm thời sau nhiều lần đăng nhập sai | `tests/test_security_phase8.py` | VERIFIED |
| Ingestion Auth | Anonymous upload (`AUTH_ENABLED=true`) bị `401`; cross-tenant upload bị `403` | `tests/test_security_phase8.py` | VERIFIED |
| Authorization / RBAC | Viewer không đọc được tài liệu `confidential`/`restricted` của phòng nhân sự | `tests/test_security_phase8.py`, `tests/test_rag_core.py` | VERIFIED |
| PostgreSQL RLS Thực tế | Truy vấn trực tiếp `documents`, `document_chunks`, `users`, `audit_logs`, `conversations`, `ingestion_jobs` dưới role `rag_app_user` với `tenant_id` khác trả về `0` | `scripts/verify_rls_isolation.py` | VERIFIED |
| Upload Security | Chặn file vượt dung lượng, path traversal (`../`), magic bytes sai, file rỗng/hỏng | `tests/test_ingestion_security.py`, `tests/test_phase4_formats_and_chunking.py` | VERIFIED |
| LLM & Citation Security | Chặn prompt injection, phát hiện citation giả/quote không khớp nguyên văn | `tests/test_rag_core.py`, `tests/test_security_phase8.py` | VERIFIED |
| API Hardening | Chặn SQL injection payload, kiểm tra HTTP security headers, SSRF URL validator | `tests/test_security_phase8.py` | VERIFIED |
| CI/CD Security Gate | `pip-audit` & Trivy `CRITICAL,HIGH` fail build | `.github/workflows/ci.yml` | IMPLEMENTED (GitHub Actions) |
