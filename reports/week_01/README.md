# Tài liệu nộp Tuần 1 — Trustworthy Enterprise RAG Platform

Thư mục này chứa bộ tài liệu thực hành và minh chứng Tuần 1 cho đối tượng học **`Document Ingestion & Chunking Module`** (Track: Backend – AI Engineering).

## Danh sách tài liệu bàn giao

1. **`Bao_Cao_Thuc_Hanh_Tuan_1_Kiem_Chung_AI.docx` & `Bao_Cao_Thuc_Hanh_Tuan_1_Kiem_Chung_AI.pdf`**
   - **Nội dung:** Thông tin chung; bảng đối chiếu 6 nhận định AI với mã nguồn thực tế kèm số dòng (`Đúng` / `Sai` / `Chưa rõ`); phần đúc kết kỹ (Mục 5 Thực hành: AI đúng ở đâu, sai ở đâu, kiểm tra bịa hàm/file, bài học rút ra).
   - **Định dạng:** 1 trang A4, font Arial.

2. **`Bang_Phan_Loai_Du_Lieu_AI_Tuan_1.docx` & `Bang_Phan_Loai_Du_Lieu_AI_Tuan_1.pdf`**
   - **Nội dung:** Bảng phân loại dữ liệu gắn với dự án *Trustworthy Enterprise RAG Platform* gồm 3 nhóm (**A. Được phép đưa vào AI**, **B. Không được đưa vào AI**, **C. Hỏi mentor trước**), mỗi nhóm 5 ví dụ cụ thể kèm lý do và nguồn chuẩn công khai **OWASP LLM02:2025**.
   - **Lưu ý:** Tài liệu học tập dự thảo, không phải chính sách chính thức của công ty và cần Mentor xác nhận.
   - **Định dạng:** 1 trang A4, bảng 3 cột, font Arial.

3. **`Phu_Luc_Minh_Chung_Tuan_1.docx` & `Phu_Luc_Minh_Chung_Tuan_1.pdf`** (kèm ảnh gốc trong `evidence/`)
   - `evidence/ev_01_swagger_ui.png`: Ảnh chụp trình duyệt Swagger UI của module đang chạy trên `uvicorn` (phiên kiểm thử chụp ở cổng `8012`; cổng mặc định trong `README.md` là `8000`).
   - `evidence/ev_02_pytest_and_api.png`: Ảnh chụp kết quả chạy thật `python -m pytest -v` (`34 passed`) và JSON trả về từ `POST /api/v1/ingestion/file`.
   - `evidence/ev_03_code_evidence.png`: Ảnh chụp trích đoạn mã nguồn thực tế (`app/ingestion/chunker.py` L31–48, L86, L103 và `app/api/routes.py` L136, L140).
   - `evidence/ev_05_owasp_llm02_detail.png` (Ảnh 4 trong Phụ lục): Ảnh chụp trang nguồn chính thức `https://genai.owasp.org/llmrisk/llm022025-sensitive-information-disclosure/`.

4. **`So_Sanh_Hai_Prompt_Tuan_1.docx` & `So_Sanh_Hai_Prompt_Tuan_1.pdf`** *(Bài tập Mở rộng — Hai cách hỏi, một câu hỏi)*
   - **Nội dung:** So sánh kết quả chạy thật của 2 prompt độc lập cho câu hỏi *"chunk_text có đảm bảo overlap đúng bằng chunk_overlap không?"*, đối chiếu trực tiếp `app/ingestion/chunker.py` và kết quả gọi thật `POST /api/v1/ingestion/text` (`chunk_size=40, chunk_overlap=10` $\rightarrow$ độ dài `38, 40, 40, 13`; overlap đo thực tế `12, 14, 10` ký tự).

5. **Bản tổng hợp đầy đủ (tại thư mục gốc dự án):**
   - `Tuan1_BaiTap_HoanChinh_CoMinhChung_ChuanWord.docx` & `.pdf`: Tổng hợp Thực hành (Bước 1–5), Bắt buộc 1, Bắt buộc 2, 4 ảnh minh chứng nhúng trực tiếp, Tự kiểm tra 5/5 câu và Sổ ghi chú.
