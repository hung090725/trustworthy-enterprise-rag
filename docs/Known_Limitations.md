# Known Limitations (Trung thực với hiện trạng hệ thống)

1. **In-memory Security & Rate-Limit Stores**: `TokenRevocationStore`, `SessionRegistry`, `PasswordResetStore`, `LoginProtectionGuard`, `ApiRateLimiter`, và `MetricsCollector` đang lưu trong RAM tiến trình (`process-local`). Khi restart server hoặc chạy nhiều worker độc lập, dữ liệu trạng thái tạm thời này sẽ reset (chưa dùng Redis/bảng DB riêng cho session revocation phân tán).
2. **Xử lý Upload đồng bộ**: Pipeline nạp tài liệu chạy đồng bộ trong request HTTP (có streaming 64KB + giới hạn 5 MB / 200 trang PDF), chưa tách sang background worker queue (Celery/Redis) cho tài liệu hàng trăm MB.
3. **PDF OCR**: `PdfDocumentLoader` (`pypdf`) chỉ trích xuất văn bản từ PDF có text layer, chưa tích hợp OCR cho PDF dạng ảnh scan.
4. **Chunking ngữ nghĩa bằng Embedding**: Đã triển khai `fixed`, `recursive`, và `structure_aware` (Heading/Page/Table), chưa triển khai semantic chunking tính cosine similarity giữa từng cặp câu liên tiếp.
5. **RBAC Join Tables**: Bảng `user_roles` và `role_permissions` đã được tạo trong PostgreSQL schema, nhưng luồng kiểm tra quyền runtime hiện đọc vai trò chính từ `User.role`.
6. **Password Reset Delivery**: `POST /api/v1/auth/password-reset/request` tạo và lưu token băm SHA-256 trong `PasswordResetStore`, chưa tích hợp gửi email qua SMTP server ngoài.
