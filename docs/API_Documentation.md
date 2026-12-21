# API Documentation

Tài liệu tương tác OpenAPI/Swagger được phục vụ trực tiếp tại `GET /docs` khi chạy server.

## 1. Health & Observability
- `GET /health` — Kiểm tra tiến trình FastAPI (`200 OK`).
- `GET /health/ready` — Kiểm tra kết nối PostgreSQL + extension `pgvector` và trạng thái `AUTH_ENABLED`.
- `GET /metrics` — Trả về metrics `http`, `database`, `embedding`, `llm`, `jobs`, `rag`, `circuit_breakers`.

## 2. Authentication (`/api/v1/auth`)
- `POST /api/v1/auth/login` — Xác thực `tenant_slug`, `email`, `password` (`scrypt` + brute-force lockout), cấp `access_token` + `refresh_token`.
- `POST /api/v1/auth/refresh` — Xoay vòng refresh token (`rotate_refresh_token`), thu hồi token cũ.
- `POST /api/v1/auth/logout` — Thu hồi ngay `access_token` / `refresh_token`.
- `GET /api/v1/auth/sessions` & `POST /api/v1/auth/sessions/revoke-all` — Quản lý & thu hồi toàn bộ phiên của user.
- `POST /api/v1/auth/password-reset/request` & `POST /api/v1/auth/password-reset/confirm` — Yêu cầu & xác nhận đặt lại mật khẩu 1 lần.
- `GET /api/v1/auth/me` — Trả thông tin danh tính từ JWT hợp lệ.

## 3. Document Ingestion (`/api/v1/ingestion`)
- `GET /api/v1/ingestion/documents` — Liệt kê tài liệu mẫu trong `DATA_DIR`.
- `POST /api/v1/ingestion/file` — Nạp file nội bộ (kiểm tra Path Traversal -> `403`).
- `POST /api/v1/ingestion/upload` — Upload multipart (`.txt`, `.md`, `.html`, `.csv`, `.pdf`, `.docx`, `.xlsx`), hỗ trợ `chunk_strategy` (`fixed` | `recursive` | `structure_aware`) và `persist_to_db`.
- `POST /api/v1/ingestion/text` — Làm sạch và cắt đoạn văn bản gửi trực tiếp.
- `DELETE /api/v1/ingestion/documents/{document_id}` — Xóa tài liệu theo tenant (yêu cầu `super_admin` / `org_admin` / `admin`) + ghi `AuditLog`.

## 4. RAG & Evaluation (`/api/v1/rag`)
- `GET /api/v1/rag/demo-profiles` — Danh sách hồ sơ demo RBAC.
- `POST /api/v1/rag/ask` — Truy xuất theo quyền → Rerank → LLM Evidence-first → Kiểm chứng trích dẫn & trả `AskResponse`.
- `POST /api/v1/rag/verify-claims` — Kiểm chứng độc lập danh sách claim và quote.
- `GET /api/v1/rag/eval/summary` — Chạy bộ kiểm chuẩn Golden QA và trả báo cáo định lượng.
- `GET /api/v1/rag/eval/history` — Xem lịch sử các lần đánh giá và phát hiện suy giảm chất lượng.

## 5. Enterprise Portal & Management (`/api/v1/admin`)
- `GET /api/v1/admin/documents` & `GET /api/v1/admin/documents/{doc_id}` — Tìm kiếm, phân trang và xem chi tiết chunk tài liệu được phép.
- `GET /api/v1/admin/jobs` — Trạng thái `ingestion_jobs`.
- `GET /api/v1/admin/users`, `GET /api/v1/admin/roles`, `GET /api/v1/admin/organizations`, `GET /api/v1/admin/audit-logs`, `GET /api/v1/admin/settings` — API quản trị có kiểm tra quyền ở Backend.
