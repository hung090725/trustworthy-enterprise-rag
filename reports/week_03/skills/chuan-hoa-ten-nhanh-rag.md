---
name: chuan-hoa-ten-nhanh-rag
description: Dùng khi cần đặt tên nhánh Git mới cho dự án trustworthy-enterprise-rag theo quy ước Conventional Commits của kho mã (feat/fix/docs/test/refactor/chore). KHÔNG dùng để đổi tên nhánh đã push lên remote (như main, week-02-submission), KHÔNG dùng để tạo tag release, và KHÔNG dùng để sửa lịch sử commit (git rebase/reset).
---

# Skill Mẫu Đã Tùy Biến: Chuẩn hóa tên nhánh Git (dự án `trustworthy-enterprise-rag`)

> Tham chiếu quy ước chung của dự án tại `reports/week_03/quy_uoc_du_an_1_trang.md` (áp dụng nguyên tắc 9PP: một file quy ước chung, skill trỏ về file chung thay vì chép lặp).

## Các bước
1. Hỏi (hoặc đọc từ yêu cầu) 3 thông tin đầu vào:
   - **Loại thay đổi** thuộc đúng 1 trong 6 nhóm đang dùng trong `git log` của dự án: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`.
   - **Mã ticket / phạm vi (scope)** theo cấu trúc thực tế của `app/` hoặc `docs/` (ví dụ: `RAG-104`, `ingestion`, `observability`, `mcp`, `finops`).
   - **Mô tả ngắn** bằng tiếng Anh hoặc tiếng Việt không dấu (3–6 từ).
2. Kiểm tra điều kiện đầu vào: nếu thiếu loại thay đổi hoặc mô tả quá chung chung (ví dụ "sua-loi", "update"), hỏi lại đúng 1 câu ngắn trước khi ghép tên.
3. Ghép tên nhánh theo định dạng chuẩn:
   `<loai>/<ma-ticket-hoac-scope>-<mo-ta-ngan>`
4. Kiểm tra tự động 4 quy tắc bắt buộc trước khi trả kết quả:
   - Chỉ chứa chữ thường (`a-z`), chữ số (`0-9`), dấu gạch chéo `/` (đúng 1 dấu ngăn cách sau `<loai>`) và dấu gạch ngang `-`.
   - Không có dấu tiếng Việt, không khoảng trắng, không gạch dưới `_`, không ký tự đặc biệt.
   - Tổng độ dài `<= 60` ký tự.
   - Không trùng với tên nhánh bảo vệ hiện có (`main`, `week-02-submission`).
5. Trả về đúng **1 tên nhánh đề xuất**, kèm giải thích ngắn từng thành phần và câu lệnh gợi ý (ở dạng văn bản để người dùng tự quyết định chạy):
   `git checkout -b <ten-nhanh>`

## Ví dụ áp dụng thực tế trong dự án `trustworthy-enterprise-rag`
- Input: Sửa lỗi lệch tên metric Prometheus và Grafana (`main.py` vs `grafana_rag_dashboard.json`), ticket `RAG-104`.
  -> Output: `fix/rag-104-align-prometheus-grafana-metrics`
- Input: Bổ sung test ranh giới `N` và `N+1` cho `tests/test_loader.py`, phạm vi `ingestion`.
  -> Output: `test/ingestion-add-loader-boundary-cases`
- Input: Cập nhật tài liệu C4 Architecture và 10 ADRs, phạm vi `dossier`.
  -> Output: `docs/dossier-update-c4-and-adr`

## Giới hạn
- Không tự chạy lệnh `git checkout -b`, `git branch -m`, hoặc `git push` khi chưa có yêu cầu thực thi rõ ràng từ người dùng.
- Không đề xuất đổi tên các nhánh đã push lên `origin` (`main`, `week-02-submission`).
- Không chèn thông tin nhạy cảm (tên khách hàng thật, token, mật khẩu, email cá nhân) vào tên nhánh.
