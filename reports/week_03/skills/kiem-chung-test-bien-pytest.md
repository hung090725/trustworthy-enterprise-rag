---
name: kiem-chung-test-bien-pytest
description: Dùng khi cần kiểm chứng độ phủ ranh giới và thiết kế bộ test case biên (dưới ngưỡng, đúng ngưỡng, vượt ngưỡng tối thiểu, rỗng/âm/None/sai kiểu) bằng pytest cho một hàm validation, giới hạn dung lượng, cấu hình chunk, quota hoặc schema có ngưỡng số cụ thể trong dự án Python/FastAPI (trustworthy-enterprise-rag). KHÔNG dùng để sửa trực tiếp mã nguồn nghiệp vụ trong thư mục app/, KHÔNG dùng để điều tra nguyên nhân một lỗi chưa rõ gốc rễ (hãy dùng agent điều tra từng bước), và KHÔNG dùng cho test tích hợp E2E đa dịch vụ (PostgreSQL/Redis/Docker).
---

# Skill Tự Viết (v1.3): Kiểm chứng & Thiết kế Test Biên (`pytest`)

> Tham chiếu quy ước chung của dự án tại `reports/week_03/quy_uoc_du_an_1_trang.md` (tóm tắt tự chứa: tệp test đặt tại `tests/test_<module>.py`, tên hàm `test_<doi_tuong>_<dieu_kien>_<ket_qua>`, đầy đủ type hints `-> None`, bố cục Arrange–Act–Assert, dùng `@pytest.mark.parametrize` cho nhóm ca lặp).

## Các bước
1. **Tiết kiệm ngữ cảnh & quy tắc khi thiếu tệp phụ thuộc**:
   - Đọc đúng hàm/lớp mục tiêu trong tệp nguồn (`app/.../*.py`), **các hằng số/regex cấp module trong cùng tệp** mà hàm tham chiếu (ví dụ `_CONTROL_CHARS_RE` ở `app/ingestion/security_scan.py:L14`), và các bài test liên quan trong `tests/test_*.py`.
   - Được phép đọc thêm tệp định nghĩa ngoại lệ (`app/core/exceptions.py`) để lấy chính xác `status_code` và `error_code` thay vì đoán. Không dán toàn bộ tệp dài hoặc log hệ thống.
   - **Quy tắc fallback**: Nếu người dùng chỉ dán đoạn code rời mà thiếu tệp phụ thuộc (`app/core/exceptions.py`, hằng số/regex ngoài hàm, hoặc tệp test hiện có), **liệt kê rõ phần thiếu và đề nghị cung cấp trước**; nếu vẫn cần sinh khung test ngay, bắt buộc gắn nhãn `# TODO [CHƯA KIỂM CHỨNG]` ở các dòng import/`status_code`/`error_code` chưa đọc được.
2. **Trích xuất sự thật từ mã nguồn**: Ghi chính xác 5 thông tin đọc trực tiếp từ code:
   - Đường dẫn tệp nguồn + số dòng (`file:Lstart-Lend`).
   - Tên hàm/lớp và toàn bộ các ngưỡng số (`N`) — bao gồm cả tham số truyền vào lẫn hằng số cứng trong code (nếu hàm có nhiều ngưỡng, tách riêng từng ngưỡng để kiểm tra).
   - Đơn vị đo và bước tiền xử lý trước khi so sánh (ví dụ: đếm theo **ký tự** `len(str)` hay **UTF-8 bytes** `size_bytes`; có `.strip()` hay `sanitize` trước khi so sánh không).
   - Điều kiện chặn thực tế (`>`, `>=`, `<`, `<=`, kiểm tra `bool`/`int`/`None`, và các điều kiện chặn phi số học như `"\x00"`, `"."`, `".."`).
   - Ngoại lệ (`Exception`), `status_code` và `error_code` thực tế (nếu có).
3. **Lập bảng 4 mức ranh giới bắt buộc** (nếu hàm có nhiều ngưỡng, lập cột/nhóm riêng cho từng ngưỡng) và đối chiếu với tệp `tests/test_*.py` hiện có:
   - **Mức 1 — Trong miền hợp lệ sát biên**:
     - Với ngưỡng trên (upper bound `N`): kiểm thử `N - 1` (số nguyên) hoặc `N - ε` (số thực `float`, chọn `ε` tỷ lệ phù hợp nhỏ hơn ngưỡng, ví dụ `min(0.1, N * 0.01)` để không nhảy sang số âm khi `N` nhỏ), và dữ liệu tối thiểu hợp lệ.
     - Với ngưỡng dưới (lower bound `N`): kiểm thử `N + 1` (số nguyên) hoặc `N + ε` (`float`).
   - **Mức 2 — Đúng tại ngưỡng (`N`) & biên trước/sau tiền xử lý**: kiểm chứng đúng nhánh cho phép hay chặn theo toán tử thực tế (`>` vs `>=`, `<` vs `<=`). Nếu hàm có bước tiền xử lý (`.strip()`, chuẩn hóa đường dẫn), bắt buộc có ca đầu vào thô vượt `N` nhưng sau tiền xử lý còn đúng `N`.
   - **Mức 3 — Vượt ra ngoài biên tối thiểu**:
     - Với ngưỡng trên: `N + 1` (nguyên) hoặc `N + ε` (`float`).
     - Với ngưỡng dưới: `N - 1` (nguyên) hoặc `N - ε` (`float`).
     - Bắt buộc kiểm tra đúng `Exception` + `status_code` + `error_code` (nếu ngoại lệ có các thuộc tính này).
   - **Mức 4 — Đầu vào bất thường & điều kiện chặn phi số học**: `None`, chuỗi rỗng/khoảng trắng, chuỗi cấm (như `"\x00"`, `"."`, `".."`), `0`, số âm, `bool` (`True`/`False`), sai kiểu (`str`/`float`/`int`), hoặc `NaN`/`inf` nếu tham số là `float`; kiểm tra thêm chuỗi tiếng Việt có dấu UTF-8 nếu ngưỡng tính theo byte/ký tự.
   - Với mỗi mức, ghi rõ: **Đã có ở dòng nào** hoặc **Còn thiếu** (nếu test cũ dùng giá trị xa biên như `200` với ngưỡng `50`, phải ghi rõ *"chưa phải test biên N+1"*).
4. **Sinh mã `pytest` bổ sung cho các ca còn thiếu**:
   - Đặt tên hàm thống nhất theo `reports/week_03/quy_uoc_du_an_1_trang.md`: `test_<doi_tuong>_<dieu_kien>_<ket_qua>`, có đầy đủ type hints (`-> None`), trình bày theo bố cục Arrange–Act–Assert.
   - Khuyến khích gom các ca cùng hành vi ở Mức 4 bằng `@pytest.mark.parametrize` để mã test gọn và dễ bảo trì.
   - Chỉ dùng fixture `tmp_path` khi hàm có đọc/ghi tệp trên đĩa (bỏ qua `tmp_path` đối với hàm thuần túy xử lý chuỗi/số).
   - Dùng `pytest.raises(...)` kiểm tra đủ `status_code` và `error_code` nếu là ngoại lệ tùy biến của dự án; với các ca cố tình truyền sai kiểu ở Mức 4 cho hàm có type hint chặt, dùng `cast(Any, ...)` hoặc chú thích `# type: ignore[arg-type]` để giữ sạch `mypy` và assert đúng ngoại lệ thực tế (`TypeError` hoặc custom Exception).
   - Không dùng dữ liệu khách hàng thật, token, mật khẩu hay API key trong dữ liệu test.
5. **Trả về đầu ra & tiêu chí đạt (Definition of Done)**:
   - Bảng đối chiếu 4 mức ranh giới kèm số dòng thực tế.
   - Đoạn mã `pytest` sẵn sàng chạy.
   - Chuỗi lệnh kiểm tra trọn gói bằng máy (tiêu chí đạt: `0 failed`, không lỗi lint/type):
     - `python -m pytest <duong_dan_file_test> -v`
     - `ruff check <duong_dan_file_test>`
     - `mypy <duong_dan_file_test>`
   - Phân tách rõ 2 nhãn cảnh báo (vẫn **không tự sửa `app/`**):
     - **`[PHÁT HIỆN BUG TRONG APP]`**: khi phát hiện lỗi sai toán tử (`>`/`>=`, off-by-one) so với đặc tả.
     - **`[LƯU Ý RỦI RO THIẾT KẾ]`**: khi code khớp đặc tả nhưng có rủi ro ở môi trường chạy thật (ví dụ đếm ký tự Unicode thay vì UTF-8 bytes trên hệ thống tệp, hoặc ném `TypeError` thô thay vì ngoại lệ tùy biến).

## Ví dụ áp dụng thực tế trong dự án `trustworthy-enterprise-rag`
- **Đầu vào**: Kiểm chứng test biên cho `max_file_size_bytes` của `TextDocumentLoader` (`app/ingestion/loader.py:L94-L122`, `L331-L360`) đối chiếu `tests/test_loader.py:L96-L114`.
- **Trích xuất sự thật**: Toán tử `size_bytes > max_file_size_bytes` (`L118`, đơn vị bytes), ngoại lệ `PayloadTooLargeError` (`status_code = 413`, `error_code = "PAYLOAD_TOO_LARGE"`, định nghĩa tại `app/core/exceptions.py:L47-L51`).
- **Kết quả đối chiếu rút gọn** (với `N = 50` bytes):
  - `49` bytes (`N - 1`): Còn thiếu → bổ sung `test_text_loader_size_below_limit_n_minus_1_succeeds`.
  - `50` bytes (`N`): Còn thiếu → bổ sung `test_text_loader_size_exact_limit_n_succeeds` (phải pass vì toán tử `>`).
  - `51` bytes (`N + 1`): Còn thiếu (`L96-L102` đang dùng `200` bytes cho ngưỡng `50` — xa biên, chưa phải `N + 1`) → bổ sung `test_text_loader_size_above_limit_n_plus_1_raises_payload_too_large`.

## Giới hạn
- Không tự ý chỉnh sửa mã nguồn nghiệp vụ trong thư mục `app/` khi người dùng chỉ yêu cầu kiểm chứng/viết test biên.
- Không được kết luận "đã có test biên `N + 1`" khi bài test hiện tại chỉ dùng số lớn hơn ngưỡng một cách tùy ý (ví dụ `200` cho ngưỡng `50` hoặc `150` cho ngưỡng `100`).
- Không bịa tên hàm, số dòng, `status_code` hoặc `error_code` nếu chưa đọc trực tiếp trong mã nguồn; nếu chưa đọc được tệp, phải ghi rõ `[CHƯA KIỂM CHỨNG]`.
- Không chèn bí mật (`.env`, JWT secret, API key) hoặc dữ liệu cá nhân thật vào dữ liệu test.
