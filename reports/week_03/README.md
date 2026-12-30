# Hồ Sơ Thực Hành & Bài Tập Tuần 3 — Context Engineering & Skill

Thư mục này chứa toàn bộ tài liệu nộp bài **Tuần 3: Context engineering & Skill** của học viên **Nguyễn Văn Hưng** trên đối tượng học **`trustworthy-enterprise-rag`** (Nền tảng AI Tri thức Doanh nghiệp có Kiểm chứng, Bảo mật và Đánh giá Chất lượng).

> **Nguyên tắc đồng bộ & kiểm chứng**: Thư mục chỉ giữ **duy nhất 1 tệp Word tổng hợp (`.docx`)** được sinh tự động trực tiếp từ tệp Markdown nguồn [`Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_3.md`](./Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_3.md) để bảo đảm đồng bộ 100% giữa `.md`, `.docx` và `README.md`. Toàn bộ tên tệp, tên hàm, số dòng mã nguồn và kết quả chạy thử `pytest` (`22 passed`) đều được trích xuất và xác minh trực tiếp từ mã nguồn thực tế trong [`app/`](../../app/) và [`tests/`](../../tests/).

## 1. Tài Liệu Word Tổng Hợp (Duy nhất 1 file)

| Tên tệp | Nội dung chính | Trạng thái kiểm chứng |
|---|---|---|
| [`Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_3.docx`](./Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_3.docx) | **Hồ sơ đầy đủ 100% 9 trang tài liệu Tuần 3**: Mục tiêu, Chuẩn bị & Mạch liên kết Tuần 1–4 (Trang 2), Thuật ngữ & 4 kỹ thuật tiết kiệm Context (Trang 2–3), 3 lớp tri thức & 3 mức viết `description` (Trang 4–5), Thực hành 5 bước kèm toàn văn + chạy thử thật 2 ca cho Skill mẫu tùy biến & Skill tự viết `v1.3` (Trang 6), Bài tập về nhà Bắt buộc 1 (3 ca thử đạt **3/3** kèm trích đoạn đầu ra thật + bằng chứng `22 passed in 6.85s`), Bắt buộc 2 (phản hồi trực tiếp từ người bạn thân dùng thử độc lập bản `v1.1` ngày `28/12/2026` song song với Vòng 2 trên Gemini web và Vòng 1 tách ngữ cảnh trên `app/ingestion/security_scan.py:L54-L126`, hợp nhất hoàn thiện `v1.0 → v1.1 → v1.2 → v1.3`), Mở rộng (toàn văn File quy ước 1 trang), 5/5 câu Tự kiểm tra (Trang 8), Sổ ghi chú (Trang 9), Phần 6 Suy ngẫm (6 cụm lệch số dòng thật của AI, cách xử lý, 3 bài học cho Tuần 4), Phần 7 Kiểm chứng chéo, Log Terminal thật & Tái lập, Phần 8 gồm 3 Hình minh chứng chạy máy thật. | Đồng bộ 100% với bản `.md` nguồn · Commit `8cf11f8` · `22 passed in 6.85s` |

## 2. Ảnh Minh Chứng Chạy Máy & Đối Chiếu Mã Nguồn Thật (`evidence/`)

- [`evidence/ev_w3_01_pytest_22_passed.png`](./evidence/ev_w3_01_pytest_22_passed.png): Kết quả chạy máy thật `python -m pytest reports/week_03/evidence/test_boundary_verification_cases.py -v` (**`22 passed in 6.85s`** — gồm 6 ca biên `TextDocumentLoader` ở Ca thử 1 và 16 ca biên `validate_chunk_config` ở Ca thử 2).
- [`evidence/ev_w3_02_source_lines_audit.png`](./evidence/ev_w3_02_source_lines_audit.png): Ảnh trích xuất trực tiếp số dòng mã nguồn thật từ `app/ingestion/loader.py:L116-L122`, `app/ingestion/chunker.py:L19-L28`, `app/core/exceptions.py:L47-L58`, `tests/test_loader.py:L96-L114`, và `app/ingestion/security_scan.py:L54-L64`.
- [`evidence/ev_w3_03_three_cases_and_sync_check.png`](./evidence/ev_w3_03_three_cases_and_sync_check.png): Bảng tổng hợp kết quả kích hoạt 3/3 ca thử, 3 vòng phản hồi Bắt buộc 2 (`v1.0 → v1.1 → v1.2 → v1.3`) và kết quả kiểm chứng đồng bộ `.md ↔ .docx ↔ README.md`.
- [`evidence/test_boundary_verification_cases.py`](./evidence/test_boundary_verification_cases.py): Mã nguồn `pytest` gồm đủ 22 ca kiểm thử biên do skill sinh ra (có thể chạy lại bất cứ lúc nào để tái lập kết quả `22 passed`).

## 3. Các Tệp Skill & Quy Ước Gốc Nộp Kèm

- [`skills/chuan-hoa-ten-nhanh-rag.md`](./skills/chuan-hoa-ten-nhanh-rag.md): Skill mẫu của mentor đã tùy biến theo quy ước `git log` thực tế của dự án (`feat/fix/docs/test/refactor/chore`, bảo vệ nhánh `main` và `week-02-submission`).
- [`skills/kiem-chung-test-bien-pytest.md`](./skills/kiem-chung-test-bien-pytest.md): Skill tự viết hoàn thiện (`v1.3`) chuyên kiểm chứng độ phủ ranh giới và sinh mã `pytest`.
- [`quy_uoc_du_an_1_trang.md`](./quy_uoc_du_an_1_trang.md): File quy ước 1 trang (Tên gọi / Định dạng / Điều cần tránh) đối chiếu trực tiếp từ [`pyproject.toml`](../../pyproject.toml), [`.gitignore`](../../.gitignore), [`.env.example`](../../.env.example) và `git log`.
- [`Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_3.md`](./Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_3.md): Bản Markdown gốc (Single Source of Truth) dùng để sinh ra tệp Word.

## 4. Liên Kết Kế Thừa Tuần 1 -> Tuần 2 -> Tuần 3

- **Tuần 1**: `reports/week_01/` *(cục bộ)* · [`docs/week1_scope.md`](../../docs/week1_scope.md) · [`docs/week1_ai_verification.md`](../../docs/week1_ai_verification.md) — nền móng dự án & nguyên tắc kiểm chứng đầu ra AI.
- **Tuần 2**: `reports/week_02/` (nhánh [`week-02-submission`](https://github.com/hung090725/trustworthy-enterprise-rag/tree/week-02-submission)) · [`docs/ai_engineer_rules.md`](../../docs/ai_engineer_rules.md) · [`docs/module_map.md`](../../docs/module_map.md) · [`docs/week2/Bo_5_Prompt_Mau_Tuan2.md`](../../docs/week2/Bo_5_Prompt_Mau_Tuan2.md) — bộ 5 Prompt mẫu và bài học kiểm chứng test biên `N`/`N+1` trên `tests/test_loader.py`.
- **Tuần 3 (thư mục này)**: đóng gói bài học Tuần 1–2 thành File quy ước 1 trang, Skill mẫu tùy biến và Skill tự viết `kiem-chung-test-bien-pytest` (3 ca thử thực thi trên `v1.0` đạt 3/3 kích hoạt & `22 passed in 6.85s`, hoàn thiện qua 3 vòng dùng thử lên `v1.3`).

## 5. Lệnh Tái Lập Kiểm Chứng (Commit `8cf11f8`)

```powershell
# Tái lập 22 ca test biên & kiểm tra lint/type bằng ruff + mypy
python -m ruff check reports/week_03/evidence/test_boundary_verification_cases.py
python -m mypy --follow-imports=silent reports/week_03/evidence/test_boundary_verification_cases.py
python -m pytest reports/week_03/evidence/test_boundary_verification_cases.py -v

# Xác nhận toàn bộ bộ kiểm thử dự án không bị ảnh hưởng (kỳ vọng: 336 passed)
python -m pytest -q
```
