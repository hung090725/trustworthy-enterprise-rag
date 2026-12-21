# Troubleshooting Guide

| Triệu chứng | Nguyên nhân | Cách khắc phục |
|---|---|---|
| `401 AUTHENTICATION_ERROR` khi gọi `/ask` hoặc `/admin/*` | `AUTH_ENABLED=true` nhưng thiếu `Authorization: Bearer <token>` hoặc token hết hạn/đã bị thu hồi | Đăng nhập lại qua `POST /api/v1/auth/login` hoặc xoay vòng qua `/refresh` |
| `503 LLM_UNAVAILABLE` | Thiếu `GEMINI_API_KEY` trong `.env`, hết quota 429, hoặc `CircuitBreaker` đang `OPEN` | Kiểm tra `.env`, chờ 30s cho Circuit Breaker `HALF_OPEN`, hoặc chuyển `AI_PROVIDER=ollama` |
| `413 PAYLOAD_TOO_LARGE` khi upload | File vượt `MAX_FILE_SIZE_BYTES` (5 MB) hoặc zip-bomb vượt ngưỡng giải nén | Giảm kích thước file hoặc tăng `MAX_FILE_SIZE_BYTES` hợp lý |
| `400 DOCUMENT_READ_ERROR` cho `.pdf` / `.docx` / `.xlsx` | File giả mạo phần mở rộng (sai magic bytes `%PDF-` / `PK\x03\x04`) hoặc PDF scan ảnh không có text | Dùng file đúng định dạng và có text layer trích xuất được |
| `ValueError: AUTH_ENABLED must be true` khi khởi động | Đặt `APP_ENV=production` hoặc `staging` nhưng quên bật `AUTH_ENABLED=true` | Đặt `AUTH_ENABLED=true` và `JWT_SECRET_KEY` đủ >= 32 ký tự |
