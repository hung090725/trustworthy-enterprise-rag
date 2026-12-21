# Maintenance Guide

## 1. Bảo trì Định kỳ
- **Xoay vòng Secrets (`JWT_SECRET_KEY`, `GEMINI_API_KEY`, `DATABASE_URL`):** Cập nhật trong `.env` / Secret Manager và restart ứng dụng; khi xoay `JWT_SECRET_KEY`, toàn bộ phiên cũ hết hiệu lực.
- **Re-embedding khi đổi model:** Kiểm tra tương thích bằng `check_reembedding_required()` (`app/db/vector_utils.py`); giữ nguyên vector cũ (`is_active=true`) cho đến khi vector mới hoàn tất trong transaction.
- **Kiểm tra RLS & Health sau nâng cấp:** Luôn chạy `GET /health/ready` và `python scripts/verify_rls_isolation.py` sau mỗi lần chạy `alembic upgrade`.
- **Giám sát `/metrics`:** Theo dõi `circuit_breakers` (`CLOSED` vs `OPEN`), `error_responses`, `cost_and_tokens`, và `process_rss_mb`.
