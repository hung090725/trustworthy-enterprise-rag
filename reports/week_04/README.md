# Hồ Sơ Thực Hành & Bài Tập Tuần 4 — Kiểm Soát & Phân Rã Quy Trình

Thư mục này chứa bài làm **Tuần 4 (Checkpoint 1 cuối Tháng 1)** của học viên **Nguyễn Văn Hưng** trên dự án **`trustworthy-enterprise-rag`**.

Toàn bộ thay đổi hàng loạt Mức 1 (sắp xếp thứ tự `import` thư viện chuẩn theo PEP 8 `I001` cho 6/11 tệp `app/ingestion/`) được làm tách riêng trên nhánh `refactor/ingestion-sort-stdlib-imports` (commit `b513a6a`, so với mốc gốc `8cf11f8` trên `main`), có đối chiếu trước–sau bằng script so AST/Token/`py_compile` và chạy lại đầy đủ `57` + `336` + `22` bài test `pytest`.

## 1. Tệp Word tổng hợp (duy nhất 1 tệp)

- [`Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_4.docx`](./Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_4.docx): Báo cáo tổng hợp 6 phần (sinh trực tiếp từ [`Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_4.md`](./Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_4.md)) gồm: tóm tắt lý thuyết Tuần 4, Bắt buộc 1 (review diff 6 tệp, bảng số Trước/Sau, nguyên văn diff), Bắt buộc 2 (lưu đồ văn bản & hình), Mở rộng (kịch bản demo 5 phút & ôn tập 5 chủ đề Quiz Checkpoint 1), phần Suy ngẫm (3 lỗi thật của AI gặp khi làm bài, cách xử lý và bài học cho Tuần 5), log chạy lệnh thật và 3 ảnh minh chứng.

## 2. Các tệp độc lập nộp kèm

- [`evidence/m1_ingestion_imports_reviewed.diff`](./evidence/m1_ingestion_imports_reviewed.diff): Diff đã review nguyên văn từ `git diff 8cf11f8..b513a6a` (`6 files changed, 12 insertions(+), 12 deletions(-)`).
- [`evidence/verify_m1_ast_equivalence.py`](./evidence/verify_m1_ast_equivalence.py): Script Python tự viết để so sánh AST, Token, ký hiệu `import`, thứ tự `I001` và `py_compile` giữa `8cf11f8` và `b513a6a`.
- [`luu_do_phan_ra_quy_trinh_ban_sach.md`](./luu_do_phan_ra_quy_trinh_ban_sach.md): Lưu đồ phân rã quy trình nạp tài liệu bản sạch dạng văn bản (Bắt buộc 2).
- [`kich_ban_demo_5_phut_checkpoint_1.md`](./kich_ban_demo_5_phut_checkpoint_1.md): Dàn ý 1 trang cho buổi Demo 5 phút Checkpoint 1 (Mở rộng).
- [`Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_4.md`](./Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_4.md): Bản Markdown gốc dùng để xuất tệp Word.

## 3. Ba ảnh minh chứng (`evidence/`)

- [`evidence/ev_w4_01_ast_token_equivalence.png`](./evidence/ev_w4_01_ast_token_equivalence.png): Kết quả chạy thật `reports/week_04/evidence/verify_m1_ast_equivalence.py 8cf11f8 b513a6a` trên 11 tệp `app/ingestion/`.
- [`evidence/ev_w4_02_before_after_pytest_and_diff.png`](./evidence/ev_w4_02_before_after_pytest_and_diff.png): Bảng đối chiếu Số Trước (`8cf11f8`) vs Số Sau (`b513a6a`), `git diff --stat` và kết quả chạy thật `pytest` (`57` + `336` + `22 passed`) + `scripts/verify_production_readiness.py`.
- [`evidence/ev_w4_03_flowchart_ingestion_hitl.png`](./evidence/ev_w4_03_flowchart_ingestion_hitl.png): Sơ đồ lưu đồ phân rã quy trình nạp tài liệu bản sạch (Bắt buộc 2).

## 4. Lệnh chạy lại để kiểm chứng

```powershell
python -m ruff check --select I001 app/ingestion/
python -m ruff check app/ingestion/
python -m mypy app/ingestion/
python reports/week_04/evidence/verify_m1_ast_equivalence.py 8cf11f8 b513a6a
git diff --stat 8cf11f8..b513a6a
python -m pytest tests/test_loader.py tests/test_chunker.py tests/test_cleaner.py tests/test_phase4_ingestion.py -v
python -m pytest -q
python -m ruff check reports/week_04/evidence/verify_m1_ast_equivalence.py
python -m mypy reports/week_04/evidence/verify_m1_ast_equivalence.py
python -m ruff check reports/week_03/evidence/test_boundary_verification_cases.py
python -m mypy --follow-imports=silent reports/week_03/evidence/test_boundary_verification_cases.py
python -m pytest reports/week_03/evidence/test_boundary_verification_cases.py -v
python scripts/verify_production_readiness.py
```
