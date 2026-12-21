# Data Lifecycle & Retention Policy (Phase 2)

## 1. Phân loại Dữ liệu (Data Classification)
- `public`: Tài liệu công khai nội bộ hoặc bên ngoài.
- `internal`: Tài liệu nghiệp vụ chung cho toàn nhân viên trong tenant.
- `confidential`: Tài liệu phòng ban nhạy cảm (HR, Tài chính, Pháp chế), yêu cầu khớp `department` hoặc cấp quyền tường minh trong `document_access_grants`.
- `restricted`: Tài liệu mật cấp cao, chỉ `super_admin`, `org_admin` hoặc người được cấp grant trực tiếp mới được truy xuất.

## 2. Vòng đời Tài liệu & Phiên bản
1. **Ingestion:** Tài liệu upload được băm SHA-256 (`file_hash_sha256`), lưu trạng thái vào `ingestion_jobs`, tạo `documents` và `document_versions` (`version_no`).
2. **Chunking & Embedding:** Mỗi chunk lưu `content_sha256`, `version_id`, `chunk_index`, `start_position`, `end_position`, `section`, `page_number`; vector lưu tại `embeddings` kèm `model_name`, `model_version`, `dimension`, `is_active`.
3. **Re-embedding:** Khi đổi model hoặc dimension, `check_reembedding_required()` phát hiện lệch không gian vector; vector mới được tạo song song với `is_active=false` rồi chuyển đổi nguyên tử trong transaction trước khi vô hiệu hóa vector cũ.
4. **Soft Delete & Cascade:** Xóa tài liệu qua API (`delete_document_securely()`) đánh dấu `deleted_at` (soft delete) và loại khỏi toàn bộ truy vấn retrieval/UI ngay lập tức; `audit_logs` lưu vết thao tác để phục vụ kiểm toán.

## 3. Bảo vệ Dữ liệu & Lưu trữ Tối thiểu
- Mật khẩu băm bằng `scrypt` (`users.hashed_password`), không lưu plaintext.
- Không lưu raw API key, JWT hoặc file upload thô không kiểm soát trong database.
- `audit_logs` lưu `action`, `resource_type`, `resource_id`, `outcome`, `request_id`, tránh lưu toàn bộ nội dung tài liệu nhạy cảm.
