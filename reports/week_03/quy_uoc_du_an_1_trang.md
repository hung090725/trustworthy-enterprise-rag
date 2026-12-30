# File Quy Ước 1 Trang — Dự án `trustworthy-enterprise-rag`

> **Đối tượng học**: Kho mã nguồn `trustworthy-enterprise-rag` (Python >= 3.11, FastAPI `0.163.2`, Pydantic `2.14.2`, SQLAlchemy `2.1.10`, Alembic `1.20.1`, PostgreSQL + `pgvector`, `pytest 9.2.0` — đối chiếu trực tiếp từ `pyproject.toml:L5-L49`).  
> **Mục đích**: Làm **một nguồn quy ước duy nhất (Single Source of Truth)** cho cả người và AI đọc trước khi viết code, tạo skill hoặc nộp báo cáo; mọi skill đều trỏ về tệp này thay vì sao chép lặp lại.

---

## 1. Quy ước Tên gọi (Naming)
- **Nhánh Git**: `<loai>/<ma-ticket-hoac-scope>-<mo-ta-ngan>` (chữ thường, gạch ngang `-`, không dấu, `<= 60` ký tự). Nhóm `<loai>` khớp `git log` thực tế: `feat`, `fix`, `docs`, `test`, `refactor`, `chore`. Nhánh chính đang dùng: `main`.
- **Commit message**: Chuẩn Conventional Commits `<loai>(<scope>): <mô tả ngắn gọn>` (ví dụ thật trong `git log`: `fix(observability): align Prometheus metrics with Grafana dashboard and add contract test`).
- **Tệp & thư mục Python**: `snake_case` toàn bộ. Tách lớp rõ trong `app/` gồm các gói thực tế: `api/`, `ingestion/`, `retrieval/`, `rag/`, `ai/`, `db/`, `core/`, `mcp/`, `evaluation/`, `observability/`, `tasks/`, `connectors/`, `channels/`, `studio/`, `ecosystem/`, `solutions/`, `static/`.
- **Hàm kiểm thử (`pytest`)**: Lưu trong `tests/test_<module>.py`, tên hàm theo mẫu `test_<doi_tuong>_<dieu_kien>_<ket_qua>` (ví dụ trong `tests/test_loader.py`: `test_loader_raises_payload_too_large_error_413`).
- **Biến môi trường**: `UPPER_SNAKE_CASE` (ví dụ trong `.env.example`: `MAX_FILE_SIZE_BYTES`, `DEFAULT_CHUNK_SIZE`, `DATABASE_URL`, `AUTH_ENABLED`, `AI_PROVIDER`, `EMBEDDING_DIMENSION`).
- **Tên Skill**: `kebab-case` ngắn gọn, gợi đúng một việc cụ thể (ví dụ `chuan-hoa-ten-nhanh-rag`, `kiem-chung-test-bien-pytest`); không đặt tên chung chung như `tro-giup` hay `xu-ly-code`.

## 2. Quy ước Định dạng (Formatting & Structure)
- **Chuẩn code Python** (khớp `pyproject.toml:L59-L80`):
  - Phiên bản mục tiêu: Python `3.11+`, độ dài dòng tối đa `120` ký tự (`line-length = 120` trong `[tool.ruff]`).
  - Lint bằng `ruff` (`[tool.ruff.lint]` `select = ["E", "F", "W", "I", "B", "S"]`) và kiểm tra kiểu tĩnh bằng `mypy` (`python_version = "3.11"`).
  - Bắt buộc có type hints cho tham số và giá trị trả về ở hàm mới.
- **Cấu trúc Skill chuẩn (4 phần bắt buộc)**:
  1. Frontmatter YAML gồm `name` và `description` (bắt buộc nêu rõ **khi nào dùng** và **khi nào KHÔNG dùng**).
  2. `Các bước`: Đánh số rõ ràng, mỗi bước tạo đầu ra kiểm tra được.
  3. `Ví dụ`: Gắn trực tiếp với tệp/hàm thật trong dự án.
  4. `Giới hạn`: Liệt kê rõ các hành động bị cấm.
- **Báo cáo & tài liệu kiểm chứng**:
  - Soạn trên **1 file gốc `.md`** trước rồi mới xuất `.docx` để đảm bảo hai bản trùng khớp 100%.
  - Mọi dẫn chứng mã nguồn phải ghi đúng `đường_dẫn:dòng_bắt_đầu-dòng_kết_thúc` và đối chiếu trực tiếp trước khi kết luận.

## 3. Điều cần tránh (Anti-Patterns & Security Boundaries)
- **Tuyệt đối không lộ bí mật**: Không ghi `GEMINI_API_KEY`, `JWT_SECRET_KEY`, `DATABASE_URL` có mật khẩu, token, hay dữ liệu khách hàng thật vào code, skill, memory, hay báo cáo. Tệp `.env` bị chặn bởi `.gitignore:L13-L16`; chỉ chia sẻ `.env.example`.
- **Không nhồi nhét Context**: Không dán cả file log hàng nghìn dòng hoặc cả kho mã vào prompt; chỉ trích đúng 30–120 dòng quanh vị trí cần xử lý và mở hội thoại mới khi đổi việc.
- **Không kết luận vượt quá bằng chứng**:
  - Không ghi *"đã test biên `N + 1`"* nếu test chỉ truyền giá trị lớn tùy ý (như `200` với ngưỡng `50`).
  - Không ghi *"tự kiểm chứng chéo 0 lỗi"* nếu ngay phía trên có bảng ghi đã phát hiện và sửa lỗi; phải ghi rõ *"đã sửa X lỗi phát hiện qua kiểm chứng, bản cuối đã khớp"*.
- **Không trộn rác học thuật vào nhánh sản xuất**: Thư mục `reports/`, `HungNV279_Nop_Tuan2/`, `Tuan1_BaiTap*`, `*.zip` đã được `.gitignore:L18-L23` loại trừ — không `git add -f` các thư mục này lên nhánh `main`.
- **Không tự chạy lệnh phá hủy**: Không đổi tên nhánh đã push (`main`, `week-02-submission`), không chạy `git reset --hard` hoặc sửa trực tiếp mã nguồn `app/` khi skill chỉ có nhiệm vụ phân tích/tạo test.
