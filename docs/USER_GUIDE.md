# User Guide (Web Portal & API)

## 1. Khởi chạy Cổng Web (`http://127.0.0.1:8000/`)
- Chạy `start_platform.bat` hoặc `python -m uvicorn main:app --host 127.0.0.1 --port 8000`.
- **Tab AI Chat & Search:** Chọn hồ sơ Demo RBAC (hoặc đăng nhập JWT tại tab **Đăng nhập**), nhập câu hỏi (hoặc `Ctrl+Enter`), xem câu trả lời kèm **Citation Viewer** (trích nguyên văn & vị trí chunk) và nút đánh giá phản hồi.
- **Tab Tài liệu & Upload:** Tải lên `.txt`, `.md`, `.html`, `.csv`, `.pdf`, `.docx`, `.xlsx`, chọn `chunk_strategy` (`structure_aware`, `recursive`, `fixed`), `classification` (`public`/`internal`/`confidential`/`restricted`) và `department`.
- **Tab Dashboard & Jobs / Evaluation / Quản trị & Audit:** Xem `/metrics`, chạy Golden Regression Gate (`/api/v1/rag/eval/summary`), quản lý user/tổ chức/audit log theo đúng quyền RBAC.
