# Kịch Bản Demo 5 Phút — Checkpoint 1 (Mở Rộng Tuần 4 — Dàn Ý 1 Trang)

- **Học viên**: Nguyễn Văn Hưng · **Ngày**: 30/12/2026 · **Dự án**: `trustworthy-enterprise-rag` · **Thời lượng**: `5 phút`

## 1. Ba ý chính trình bày trong 5 phút

| Mốc giờ | Ý chính | Thao tác mở trực tiếp trên máy | Điểm chốt |
| :---: | :--- | :--- | :--- |
| **`0:00–1:30`** | **Ý 1: Giữ đúng Mức 1 trên nhánh riêng và loại phần sửa lan** | Mở `git branch -a` và `reports/week_04/evidence/m1_ingestion_imports_reviewed.diff` trên nhánh `refactor/ingestion-sort-stdlib-imports` (`b513a6a`). Chỉ 2 chỗ AI gợi ý thêm (`app/ingestion/chunker.py:L141-L142`, `app/ingestion/security_scan.py:L16-L17`) đã loại bỏ. | Chỉ chạm đúng **6/11 tệp** `app/ingestion/`, **`+12/-12` dòng**, nhánh `main` giữ nguyên. |
| **`1:30–3:15`** | **Ý 2: Chứng minh bằng số TRƯỚC và SAU thay vì lời AI** | Chạy `ruff check --select I001 app/ingestion/` (`6` lỗi → `All checks passed!`), `mypy app/ingestion/` (`17→17` lỗi cũ, `0` lỗi mới), `python reports/week_04/evidence/verify_m1_ast_equivalence.py 8cf11f8 b513a6a`, và đối chiếu `pytest` (`57`, `336`, `22 passed`) + `scripts/verify_production_readiness.py`. | **6/6 tệp** (`28` class, `77` hàm) trùng `100%` AST/Token, `1,796L/72,486B` không đổi, `py_compile 11/11` sạch, `ruff` giảm `11→5`. |
| **`3:15–4:30`** | **Ý 3: Lưu đồ nạp tài liệu sẵn sàng cho Tuần 5** | Mở `reports/week_04/evidence/ev_w4_03_flowchart_ingestion_hitl.png` (`POST /api/v1/ingestion/upload`): chỉ rõ Input, các nhánh `IF/ELSE`, **4 điểm dừng chờ 3 nhóm `[NGƯỜI DUYỆT]` (`B3`, `B4`, `B5`, `B6`)** và Output. | Khớp hàm thật và nối thẳng sang bước duyệt (`app/rag/workflows.py:L253-L376`) & MCP (`app/mcp/server.py`) tuần sau. |
| **`4:30–5:00`** | **Chốt & Hỏi đáp** | Nhắc bài học *"không đổi hành vi phải chứng minh bằng công cụ đo trước–sau"* và mời mentor hỏi. | Sẵn sàng trả lời câu hỏi khó nhất bên dưới. |

## 2. Một câu trả lời cho câu hỏi khó nhất

> **Câu hỏi khó nhất**: *"Đảo thứ tự `import` Python dù qua `ruff` vẫn có thể gây `circular import` hoặc đổi hiệu ứng khởi tạo. Bạn dựa vào đâu để chắc chắn 100% không hỏng thay vì tin lời AI?"*

**Câu trả lời ngắn (30 giây)**:
1. **Kiểm chứng cấu trúc & lint/type trước–sau**: `ruff 0.17.8` xác nhận lỗi `I001` giảm `6 → 0` (`All checks passed!`), `mypy 2.5.0` không phát sinh thêm lỗi kiểu (`17 → 17`), còn `reports/week_04/evidence/verify_m1_ast_equivalence.py` chứng minh 6/6 tệp giữ nguyên `100%` AST (`28` class, `77` hàm), Token và `1,796` dòng / `72,486` bytes.
2. **Chỉ đảo trong nhóm thư viện chuẩn**: Không đổi thứ tự giữa các tầng thư viện và giữ nguyên 6 lệnh `import` trong hàm của 6 tệp mục tiêu (`app/ingestion/loader.py:L202, L287, L319`; `app/ingestion/state_machine.py:L244, L251, L262`) để không nạp sớm `google.genai`.
3. **Biên dịch & test đầy đủ trên nhánh riêng**: `py_compile` sạch `11/11` tệp, chạy qua `57` + `336` + `22` bài test và `scripts/verify_production_readiness.py` (`ALL CHECKS PASSED`); nhánh MR tách riêng nên hoàn tác chỉ tốn 1 lệnh.
