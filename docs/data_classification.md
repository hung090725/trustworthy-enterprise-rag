# Bảng phân loại an toàn dữ liệu khi làm việc với AI (Dự thảo học tập)

> **Lưu ý quan trọng:** Đây là tài liệu học tập dự thảo phục vụ thực hành phân loại an toàn thông tin trong dự án **Trustworthy Enterprise RAG Platform (Tuần 1)**. Tài liệu này **không tự khẳng định hay thay thế chính sách bảo mật nội bộ chính thức** của bất kỳ tổ chức thực tế nào. Khi làm việc trên dự án công ty thật, luôn xác nhận lại với Mentor, Quản lý dự án hoặc bộ phận An toàn thông tin.

---

## Bảng phân loại dữ liệu (Được phép / Không được phép / Hỏi mentor)

| Nhóm quyết định | Loại dữ liệu / Tài nguyên | Ví dụ cụ thể (liên quan đến module Ingestion & RAG) | Lý do & Điều kiện xử lý |
|-----------------|---------------------------|-----------------------------------------------------|-------------------------|
| **ĐƯỢC PHÉP** | 1. Dữ liệu giả lập tự tạo (Mock / Synthetic Data) | 5 file tài liệu mẫu của doanh nghiệp giả lập `ABC Corporation` trong `data/mock_documents/` (email `@abc-corp.example.com`, số máy lẻ giả `Ext. 101`). | Dữ liệu nhân tạo hoàn toàn, không gắn với cá nhân hay công ty thật nào. |
| **ĐƯỢC PHÉP** | 2. Kiến thức kỹ thuật & tài liệu chuẩn công khai | Tài liệu chuẩn của FastAPI, Pytest, OWASP Top 10 for LLM Applications, RAGAS, NIST AI RMF 1.0. | Thông tin mở công khai, không chứa bí mật doanh nghiệp. |
| **ĐƯỢC PHÉP** | 3. Mã nguồn học tập tự viết (không chứa secrets) | File `app/ingestion/chunker.py`, `cleaner.py`, `tests/test_chunker.py` viết cho bài thực hành với biến cấu hình đọc từ `.env.example`. | Mã nguồn tự tạo để học tập, không chứa API key, mật khẩu hay logic độc quyền khách hàng. |
| **ĐƯỢC PHÉP** | 4. Cấu trúc schema & ví dụ JSON trừu tượng | Schema `ChunkMetadataSchema` (`source_file`, `chunk_index`, `content`, `start_position`, `end_position`). | Chỉ mô tả kiểu dữ liệu kỹ thuật, không chứa dữ liệu bản ghi thật. |
| **ĐƯỢC PHÉP** | 5. Mẫu tệp cấu hình rỗng (`.env.example`) | File `.env.example` chứa giá trị mặc định `DEFAULT_CHUNK_SIZE=500`, `DATA_DIR=data/mock_documents`. | Không chứa khóa xác thực, token hay chuỗi kết nối cơ sở dữ liệu thật. |
| **KHÔNG ĐƯỢC PHÉP** | 1. Khóa API, token & thông tin xác thực thật | OpenAI/Gemini API Key, Vector DB Secret Key, JWT Secret, mật khẩu tài khoản hoặc chuỗi kết nối DB production. | Bí mật hệ thống; nếu lộ vào hội thoại/log AI bên ngoài có thể bị chiếm quyền và phải thu hồi khẩn cấp. |
| **KHÔNG ĐƯỢC PHÉP** | 2. Thông tin định danh cá nhân (PII) thật | Họ tên thật, số CCCD, email cá nhân/nhân viên thật, số điện thoại thật, địa chỉ nhà riêng trong tài liệu hoặc log. | Vi phạm quyền riêng tư và rủi ro lộ thông tin nhạy cảm (OWASP LLM02). |
| **KHÔNG ĐƯỢC PHÉP** | 3. Tài liệu nội bộ mật hoặc hợp đồng khách hàng thật | Hợp đồng ký kết, bảng lương nhân sự, báo cáo tài chính chưa công bố, tài liệu dự án khách hàng thật. | Tài sản thông tin nhạy cảm; tuyệt đối không dán lên công cụ AI công cộng khi chưa được phê duyệt bằng văn bản. |
| **KHÔNG ĐƯỢC PHÉP** | 4. Nhật ký (log) hệ thống production nguyên bản | Log chứa đồng thời `user_id` thật, địa chỉ IP thật, cookie phiên làm việc hoặc nội dung tài liệu thật người dùng vừa truy vấn. | Dễ làm lộ cả danh tính người dùng lẫn nội dung truy vấn nhạy cảm. |
| **KHÔNG ĐƯỢC PHÉP** | 5. Tập dữ liệu kiểm thử lấy nguyên từ khách hàng | Bộ file `.txt`/`.pdf` thật trích xuất từ kho lưu trữ của doanh nghiệp để thử nghiệm hàm `chunk_text()`. | Chứa ngữ cảnh kinh doanh thật và có thể ẩn chứa PII chưa được lọc sạch. |
| **HỎI MENTOR** | 1. Dữ liệu thống kê hoặc log đã xóa định danh | Dữ liệu kiểm thử chỉ giữ `doc_category="HR"`, `cleaned_char_count=1420`, `created_at="2026-01-15"` sau khi đã bỏ hoàn toàn `user_id` và nội dung nhạy cảm. | Cần mentor/ATTM xác nhận quy trình ẩn danh đã đạt chuẩn chưa trước khi đưa vào công cụ AI được duyệt. |
| **HỎI MENTOR** | 2. Nhãn phân quyền (Role / Department metadata) | Nhãn nhóm quyền như `role="viewer"`, `access_level="department_restricted"` dùng để thiết kế luồng lọc RBAC. | Cần hỏi phạm vi công cụ AI được phép dùng (công cụ nội bộ doanh nghiệp hay công cụ bên ngoài). |
| **HỎI MENTOR** | 3. Mã nguồn dự án nội bộ của doanh nghiệp | File xử lý nghiệp vụ thuộc repository riêng của công ty (dù đã xóa API key). | Tùy thuộc công cụ AI có nằm trong danh sách được công ty ký thỏa thuận bảo mật (DPA/Enterprise) hay không. |
| **HỎI MENTOR** | 4. Tài liệu thiết kế kiến trúc & sơ đồ hệ thống thật | Sơ đồ luồng dữ liệu chi tiết, tên service nội bộ, tên bảng CSDL thật của dự án công ty. | Có thể làm lộ bề mặt tấn công hoặc kiến trúc nội bộ nếu đưa ra ngoài môi trường được cấp phép. |
| **HỎI MENTOR** | 5. Dữ liệu mẫu có nguồn gốc bán thật (đã che một phần) | Một đoạn văn bản quy trình thật đã thay tên công ty và che tên người nhưng vẫn giữ nguyên quy tắc nghiệp vụ đặc thù. | Cần mentor xác nhận mức độ che/ẩn danh đã đủ an toàn hay phải viết lại hoàn toàn thành dữ liệu giả lập. |
