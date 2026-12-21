# Giai đoạn 11 & 12 — Observability, Reliability & Enterprise UX

## 1. Observability & Reliability (`app/core/`)

- **Structured JSON Logging (`logging_config.py`)**: Xuất log 1 dòng JSON kèm `timestamp`, `level`, `request_id`, `correlation_id`, tự động che `password=...`, JWT `eyJ...`, `AIza...`, `postgresql://...`, CCCD, SĐT, Email (`sanitize_log_text`).
- **Correlation & Request Tracing (`main.py`)**: Middleware hỗ trợ `X-Request-ID` và `X-Correlation-ID`, ghi nhận `MetricsCollector.record_http()` và `record_error_code()` mà không bao giờ trả stack trace cho client.
- **Monitoring chi tiết (`metrics.py` & `GET /metrics`)**: Theo dõi `http`, `database`, `embedding`, `llm`, `jobs`, `rag`, `error_codes`, và trạng thái `circuit_breakers`.
- **Circuit Breaker (`resilience.py`)**: Bảo vệ `embedding_provider` và `llm_provider` (`CLOSED -> OPEN -> HALF_OPEN`), ngắt nhanh `503` khi dịch vụ phụ thuộc gián đoạn, kết hợp Retry có giới hạn (`max_retries`) và Timeout (`30s`).
- **Đánh giá Background Job Queue**: Với quy mô hiện tại (upload <= 5 MB, < 200 trang PDF), xử lý đồng bộ + `IngestionJob` tracking trong PostgreSQL giúp đơn giản hóa vận hành Modular Monolith. Khi mở rộng batch hàng nghìn tài liệu lớn, kiến trúc đã sẵn sàng tách `IngestionJob` sang worker queue (Celery / Dramatiq / Redis) mà không đổi API contract.

## 2. Enterprise UX (`app/static/index.html` & `app/api/admin_routes.py`)

- Đáp ứng đủ 15 màn hình/chức năng: Login, Dashboard, Document Management (Search + Pagination), Upload Document, Ingestion Status, Document Detail, Knowledge Search, AI Chat, Citation Viewer, User Management, Role & Permission Management, Organization Management, Evaluation Dashboard, Audit Logs, System Settings.
- **Không phụ thuộc Frontend**: Mọi lọc quyền tài liệu (`/api/v1/admin/documents*`), quản trị (`/users`, `/audit-logs`, `/settings`), và xóa tài liệu (`DELETE /documents/{id}`) đều bắt buộc kiểm tra tại Backend.
