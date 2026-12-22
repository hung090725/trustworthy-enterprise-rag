# Hướng Dẫn Sử Dụng Nhanh — Trustworthy Enterprise AI Platform

Tài liệu này giúp bạn dùng ngay toàn bộ nền tảng chỉ bằng trình duyệt web, không cần nhớ lệnh phức tạp.

## 1. Cách mở và sử dụng trên trình duyệt
1. Mở trình duyệt và truy cập: **http://127.0.0.1:8000**
2. **Di chuột** lên bất kỳ nút bấm hoặc ô nhập nào và **giữ khoảng 0.5 giây** → khung hướng dẫn tiếng Việt sẽ tự hiện ra giải thích nút đó làm gì.

## 2. Dùng từng chức năng chính (theo 8 Tab bên trái)
1. **AI Chat & Citation Viewer**:
   - Chọn **Hồ sơ Quyền (Demo RBAC)** ở cột trái (ví dụ: `Nhân viên HR`, `Nhân viên Sales`, `Admin`, hoặc `Tenant khác` để thấy tài liệu mật bị chặn tuyệt đối thế nào).
   - Nhập câu hỏi vào ô chat và bấm **Gửi** → hệ thống hiển thị tiến trình thời gian thực (SSE Streaming), câu trả lời và khung **Citation Viewer** trích dẫn nguyên văn từ tài liệu.
   - Bấm **Lưu xuống DB (PostgreSQL + pgvector)** nếu muốn truy vấn trực tiếp trên Neon PostgreSQL.
2. **Tài liệu & Upload**:
   - Kéo/chọn file (`.txt`, `.pdf`, `.docx`, `.xlsx`, `.md`, `.html`, `.csv`), chọn mức độ bảo mật (`public`, `internal`, `confidential`, `restricted`) rồi bấm **Upload & Nạp tri thức**.
3. **Studio & Tiện ích AI** *(Mới — gom tất cả tính năng nâng cao về 1 chỗ)*:
   - **Verified Document Studio**: Nhập chủ đề (vd: `nghỉ phép`) → bấm **Tạo Báo cáo Markdown**, **Tải Word (.docx)**, hoặc **Tạo Quiz Đào tạo**.
   - **Agentic Workflows**: Dán 2 phiên bản quy định → bấm **So sánh Phiên bản**, **Tải Excel (.xlsx)**, **Kiểm tra Tuân thủ**, hoặc **Tạo Nháp Đơn (HITL)** rồi bấm **Phê duyệt & Thực thi**.
   - **Zero-Trust Security & LLMOps**: Bấm **Chạy Red-Teaming** (kiểm tra chặn Jailbreak/Base64), **Kiểm tra & Xuất ISO** (ISO 27001/42001 + Hash-Chain Audit), **Khoảng trống Tri thức**, hoặc **Trạng thái Scale**.
4. **Dashboard & Jobs / Evaluation Dashboard / Quản trị & Audit**:
   - Xem độ trễ, chi phí USD ước tính, chạy chấm điểm Golden QA, tạo user/grant quyền, xem audit logs và bật/tắt tài liệu.

## 3. Tích hợp với phần mềm khác (MCP, Widget, Bot, API Key)
- **Tài liệu API tương tác (Swagger)**: Mở **http://127.0.0.1:8000/docs**
- **Nhúng Chat Widget lên web khác**:
  ```html
  <script src="http://127.0.0.1:8000/static/widget.js" data-tenant="abc-corp"></script>
  ```
- **Cắm vào Antigravity / Claude Desktop / Cursor (MCP Server)**:
  - Endpoint MCP JSON-RPC 2.0: `POST http://127.0.0.1:8000/api/v1/mcp`
  - Manifest: `GET http://127.0.0.1:8000/api/v1/mcp/manifest`
