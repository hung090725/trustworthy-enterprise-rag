# Hồ Sơ Thực Hành & Bài Tập Tuần 2 — AI Engineering

Thư mục này chứa toàn bộ tài liệu Word (`.docx`) và hình ảnh minh chứng cho **Tuần 2: Đọc hiểu mã nguồn, kiểm chứng & thiết kế Prompt có cấu trúc** trên đối tượng học **Document Ingestion & Chunking Module** thuộc dự án **Trustworthy Enterprise RAG Platform**.

> **Lưu ý định dạng nộp bài:** Theo yêu cầu thực tế, thư mục này chỉ lưu định dạng **Microsoft Word (`.docx`)** kèm ảnh minh chứng (không xuất file PDF vào repository). Toàn bộ các tuyên bố kỹ thuật, tên hàm và số dòng code đều đã được đối chiếu trực tiếp với mã nguồn trong [`app/`](../../app/) và kết quả chạy thử thực tế (`pytest` & FastAPI).

## Danh Sách Tài Liệu Word

| STT | Tên tệp | Nội dung chính | Dung lượng / Số trang |
|---|---|---|---|
| 1 | [`Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_2.docx`](./Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_2.docx) | **Hồ sơ tổng hợp đầy đủ Tuần 2**: Bước đệm 9PP (Module Map & Glossary), Bước 1 (So sánh 3 cấp độ Prompt Tệ/Khá/Tốt), Bước 2 & 3 (3 lượt hỏi đọc hiểu + kiểm chứng 3 cách: đối chiếu code, chạy `pytest`/HTTP thực tế, hỏi chéo Agent QA), Bước 4 & Bắt buộc 2 (Sơ đồ luồng `POST /api/v1/ingestion/upload` + bảng đối chiếu từng nút), Bước 5 & Bắt buộc 1 (Bộ 5 Prompt mẫu hoàn chỉnh), Bài mở rộng (Cải tiến Prompt Trước/Sau), 5/5 câu Tự kiểm tra và Sổ ghi chú. | ~328 KB / 13 trang |
| 2 | [`Bo_5_Prompt_Mau_Tuan_2.docx`](./Bo_5_Prompt_Mau_Tuan_2.docx) | **Bài tập Bắt buộc 1 (Bản tách riêng)**: Bộ 5 Prompt mẫu chuẩn 6 thành phần kèm ví dụ đầu vào, kết quả chạy thực tế, nhận xét ưu/nhược điểm và nguồn kiểm chứng `[file:dòng]`. | ~41 KB / 3 trang |
| 3 | [`So_Do_Luong_Chuc_Nang_Tuan_2.docx`](./So_Do_Luong_Chuc_Nang_Tuan_2.docx) | **Bài tập Bắt buộc 2 (Bản tách riêng)**: Sơ đồ luồng chi tiết endpoint `POST /api/v1/ingestion/upload` (Happy Path + 8 nhánh lỗi), phiên bản ASCII đọc nhanh và bảng đánh dấu kiểm chứng từng nút với code thật. | ~169 KB / 3 trang |

## Ảnh Minh Chứng Kèm Theo

- [`evidence/ev_w2_01_flowchart.png`](./evidence/ev_w2_01_flowchart.png): Sơ đồ luồng `POST /api/v1/ingestion/upload` gắn thẻ kiểm chứng `[file:dòng]` và 8 nhánh ngoại lệ HTTP.
- [`evidence/ev_w2_02_live_probe_and_pytest.png`](./evidence/ev_w2_02_live_probe_and_pytest.png): Kết quả chạy `python -m pytest -v` (`34 passed`) và kiểm thử HTTP thực tế trên FastAPI (`415`, `400`, `400`, `403`, `200`).
- [`evidence/ev_w2_03_code_lines_audit.png`](./evidence/ev_w2_03_code_lines_audit.png): Ảnh trích xuất đối chiếu trực tiếp mã nguồn thật (`routes.py`, `pipeline.py`, `chunker.py`, `cleaner.py`, `main.py`) kèm số dòng chính xác (Cách 1).
- [`evidence/ev_w2_04_prompt_comparison_and_crosscheck.png`](./evidence/ev_w2_04_prompt_comparison_and_crosscheck.png): Minh chứng chạy tách biệt 3 cấp độ Prompt (Bước 1) và kết quả Hỏi chéo QA độc lập (Cách 3).

## Tài Liệu Markdown Liên Quan

- [`docs/ai_engineer_rules.md`](../../docs/ai_engineer_rules.md): Bộ quy tắc làm việc AI Engineer (Tích hợp Tuần 1 & Tuần 2).
- [`docs/module_map.md`](../../docs/module_map.md): Bản đồ cấu trúc module (13 file) & Bảng thuật ngữ (8 thuật ngữ).
- [`docs/week2/Bo_5_Prompt_Mau_Tuan2.md`](../../docs/week2/Bo_5_Prompt_Mau_Tuan2.md): Bản Markdown nguồn của Bộ 5 Prompt mẫu & Tự kiểm tra.
- [`docs/week2/So_Do_Luong_Chuc_Nang_Tuan2.md`](../../docs/week2/So_Do_Luong_Chuc_Nang_Tuan2.md): Bản Markdown nguồn của Sơ đồ luồng chức năng & đối chiếu kiểm chứng.
