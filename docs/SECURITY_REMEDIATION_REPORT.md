# Security Remediation Report (Phase 1)

## 1. Các lỗ hổng Critical & High đã khắc phục

| ID | Vấn đề | Nguyên nhân gốc rễ | Giải pháp đã triển khai | File thay đổi | Trạng thái |
|---|---|---|---|---|---|
| SEC-01 | Endpoint ingestion thiếu auth & cho tự tạo tenant | `/upload`, `/file`, `/text` không khai báo `resolve_request_user`, tự tạo `Tenant` từ `tenant_slug` | Bắt buộc `Depends(resolve_request_user)` + `_enforce_ingestion_write_policy()`, cô lập tạo tenant sang `POST /api/v1/admin/organizations` (`super_admin`) | `app/api/routes.py`, `app/api/admin_routes.py` | VERIFIED |
| SEC-02 | RLS thiếu trên 6 bảng lõi & thiếu `FORCE ROW LEVEL SECURITY` + owner có `BYPASSRLS` | `0003` chỉ bật RLS cho 16 bảng mới; Neon `neondb_owner` có `rolbypassrls=true` | Tạo migration `0005` (`FORCE RLS` cho 22 bảng) và `0006` (role `rag_app_user NOBYPASSRLS`), `SET LOCAL ROLE rag_app_user` trong `set_tenant_context()` | `alembic/versions/0005_complete_rls_and_force.py`, `0006_rag_app_user_nobypassrls.py`, `app/db/session.py` | VERIFIED |
| SEC-03 | `/eval/summary`, `/eval/history`, `/verify-claims` thiếu auth dependency | Chưa gắn `Depends(resolve_request_user)` | Bổ sung `Depends(resolve_request_user)` và test `AUTH_ENABLED=true` trả `401` | `app/rag/routes.py`, `tests/test_database_engineering.py` | VERIFIED |
| SEC-04 | `/health/ready` báo `ready` khi chưa có DB ở production | `overall` coi `not configured` là `ready` | Phân biệt `demo_ready` (`development`) và `503 not_ready` (`staging`/`production`) | `main.py` | VERIFIED |
| SEC-05 | CI/CD bỏ qua lỗ hổng dependency/container | `pip-audit ... \|\| true` và Trivy `exit-code: "0"` | Bỏ `\|\| true`, đặt Trivy `exit-code: "1"` cho `CRITICAL,HIGH` | `.github/workflows/ci.yml` | IMPLEMENTED |
| SEC-06 | CORS thiếu `DELETE` | `allow_methods` chỉ có `GET, POST, OPTIONS` | Mở rộng `GET, POST, DELETE, OPTIONS` khớp API xóa tài liệu | `main.py` | VERIFIED |
