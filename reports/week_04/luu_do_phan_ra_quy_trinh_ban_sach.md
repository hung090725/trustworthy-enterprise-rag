# Lưu Đồ Phân Rã Quy Trình Bản Sạch — Tuần 4 (Bắt Buộc 2)

- **Học viên**: Nguyễn Văn Hưng
- **Ngày hoàn thành**: 30/12/2026
- **Dự án**: `trustworthy-enterprise-rag`
- **Quy trình được phân rã**: Tiếp nhận, kiểm tra an toàn, duyệt rủi ro và nạp tài liệu mới vào kho tri thức (`POST /api/v1/ingestion/upload`)

---

## 1. Bốn thành phần của quy trình

| Thành phần | Nội dung cụ thể gắn với mã nguồn dự án |
| :--- | :--- |
| **1. Input** | - **Nguồn lấy từ đâu**: Giao diện web (`app/static/`) hoặc ứng dụng nội bộ gọi API `POST /api/v1/ingestion/upload` kèm thông tin đăng nhập JWT (`app/api/routes.py:L220-L253`).<br>- **Định dạng**: `multipart/form-data` chứa tệp tài liệu (`TXT`, `MD`, `HTML`, `CSV`, `PDF`, `DOCX`, `XLSX`, ảnh), mức bảo mật (`public`, `internal`, `confidential`, `restricted`), phòng ban, tham số cắt đoạn và cờ chạy nền/lưu CSDL. |
| **2. Điều kiện** | - **Nếu thiếu hoặc sai thông tin**: thiếu quyền, sai tham số, sai định dạng, tệp rỗng hoặc quá dung lượng (`B1–B2`) → dừng ngay, báo lỗi HTTP rõ ràng.<br>- **Nếu bị trùng**: so mã `SHA-256` (`B5`), trùng `100%` bản đang có thì dùng lại bản ghi cũ, không xử lý lại.<br>- **Khi nào dừng và hỏi người**: có chữ ẩn nghi gài lệnh/bộ đọc trả phí (`B3`), tài liệu mức `restricted` hoặc chứa thông tin nhạy cảm (`B4`), cập nhật bản cũ (`B5`), hoặc kiểm tra chất lượng sau nạp bị tụt (`B6`) → chuyển **`[NGƯỜI DUYỆT]`**. |
| **3. Hành động** | 6 bước tuần tự `B1 → B6`, mỗi bước kiểm tra được bằng hàm thật trong repo: `_enforce_ingestion_write_policy` (`app/api/routes.py:L49-L64`), `validate_chunk_config` (`app/ingestion/chunker.py:L19-L28`), `sanitize_filename` (`app/ingestion/security_scan.py:L54-L64`), `_read_upload_with_limit` (`app/api/routes.py:L114-L131`), `verify_file_signature` & `detect_hidden_text_prompt_injection` (`app/ingestion/security_scan.py:L146-L244`), `select_document_parser_tier` & `enforce_ospo_ocr_license` (`app/ingestion/ocr.py:L140-L201`), `mask_pii` (`app/core/pii.py:L80-L110`), `sha256_bytes` & `compute_incremental_chunk_diff` (`app/ingestion/incremental.py:L24-L66`), `compare_document_versions` (`app/rag/workflows.py:L29-L80`), `process_raw_text` (`app/ingestion/pipeline.py:L137-L181`), `run_regression_suite` (`app/evaluation/regression.py:L53-L132`). |
| **4. Output** | - **Đầu ra**: Phản hồi `IngestResponse` (tên tệp, số đoạn đã cắt, mã tài liệu hoặc mã tác vụ chạy nền), báo cáo kiểm tra hồi quy, hoặc mã lỗi HTTP (`400`/`403`/`413`/`415`/`422`/`503`) / bản chờ duyệt (`app/rag/workflows.py:L232-L250`).<br>- **Người nhận**: Người tải tệp nhận kết quả API; bộ phận quản trị/QA nhận nhật ký và báo cáo chất lượng.<br>- **Người duyệt**: Quản trị bảo mật (`B3`), Trưởng phòng / Quản trị viên (`B4`), Chủ sở hữu tài liệu / QA (`B5`, `B6`). |

---

## 2. Lưu đồ dạng văn bản bản sạch

```text
INPUT: Yêu cầu POST /api/v1/ingestion/upload (tệp tài liệu, người dùng/JWT, mức bảo mật,
       phòng ban, cấu hình cắt đoạn, cờ chạy nền background, cờ lưu CSDL persist_to_db)

B1. Kiểm tra quyền & tính hợp lệ đầu vào
    (app/api/routes.py:L49-L64, L255-L300; app/ingestion/chunker.py:L19-L28; app/ingestion/security_scan.py:L54-L64)
    - Kiểm tra mức bảo mật thuộc {public, internal, confidential, restricted} và quyền ghi của người dùng
    - Kiểm tra cấu hình cắt đoạn, làm sạch tên tệp và đối chiếu phần mở rộng cho phép
    IF thiếu quyền, sai tham số, tên tệp không hợp lệ hoặc sai định dạng:
        -> Dừng ngay, trả lỗi HTTP 400 / 403 / 415 / 422 kèm lý do cụ thể
    ELSE: sang B2

B2. Đọc tệp có giới hạn dung lượng & kiểm tra tệp rỗng (app/api/routes.py:L114-L131, L302-L304)
    - Đọc từng khối 64 KB qua _read_upload_with_limit để tránh đọc cả tệp quá lớn vào RAM
    IF dung lượng vượt MAX_FILE_SIZE_BYTES hoặc tệp rỗng (0 byte):
        -> Dừng đọc sớm, trả lỗi HTTP 413 (quá dung lượng) hoặc 400 (tệp rỗng)
    ELSE: sang B3

B3. Quét an toàn tệp & chọn bộ đọc phù hợp
    (app/ingestion/security_scan.py:L146-L244; app/ingestion/ocr.py:L140-L201; app/ingestion/pipeline.py:L46-L106)
    - Kiểm tra chữ ký tệp, chống tệp nén giả mạo, quét mã độc, quét chữ ẩn nghi gài lệnh
    - Chọn bộ đọc phù hợp với loại tệp và kiểm tra danh sách bộ đọc được phép dùng
    IF phát hiện mã độc, tệp giả định dạng hoặc bộ đọc nằm trong danh sách cấm:
        -> Chặn ngay (HTTP 400 / 403) và ghi nhật ký sự cố
    ELSE IF phát hiện chữ ẩn nghi ngờ gài lệnh hoặc cần dùng bộ đọc trả phí:
        -> Tạm dừng, gửi trích đoạn cảnh báo cho [NGƯỜI DUYỆT #1: Quản trị bảo mật]
           IF [NGƯỜI DUYỆT #1] từ chối: -> Hủy yêu cầu và lưu nhật ký
           ELSE ([NGƯỜI DUYỆT #1] xác nhận an toàn / cho phép): sang B4
    ELSE: sang B4

B4. Trích xuất chữ, làm sạch & quét thông tin nhạy cảm
    (app/core/pii.py:L80-L110; app/rag/workflows.py:L232-L250)
    - Trích văn bản từ tệp, làm sạch và quét thông tin nhạy cảm (CCCD, email, API key, số tài khoản)
    IF tài liệu ở mức "restricted" HOẶC phát hiện thông tin nhạy cảm chưa được che:
        -> Che thử phần nhạy cảm bằng mask_pii, tạo phiếu chờ duyệt -> [NGƯỜI DUYỆT #2: Trưởng phòng / Quản trị viên]
           IF [NGƯỜI DUYỆT #2] từ chối: -> Dừng nạp, không đưa vào kho tri thức
           ELSE ([NGƯỜI DUYỆT #2] đồng ý bản gốc hoặc bản đã che): sang B5
    ELSE: sang B5

B5. Kiểm tra trùng lặp, so sánh phiên bản & cắt đoạn
    (app/ingestion/incremental.py:L24-L66; app/rag/workflows.py:L29-L80; app/ingestion/pipeline.py:L137-L181)
    - Tính mã băm SHA-256 của tài liệu và so sánh với phiên bản đang có trong cùng tenant
    IF mã SHA-256 trùng hoàn toàn bản đang hoạt động:
        -> Không xử lý lại, trả về bản ghi cũ để tránh trùng dữ liệu
    ELSE IF là bản sửa đổi của tài liệu cũ:
        -> Chạy compare_document_versions lập bảng thay đổi -> [NGƯỜI DUYỆT #3: Chủ sở hữu tài liệu]
           IF [NGƯỜI DUYỆT #3] yêu cầu chỉnh sửa lại: -> Trả về người gửi kèm bảng khác biệt
           ELSE ([NGƯỜI DUYỆT #3] xác nhận cập nhật): chỉ cắt và nhúng lại phần thay đổi -> sang B6
    ELSE (tài liệu mới hoàn toàn):
        -> Cắt văn bản thành các đoạn theo cấu hình đã chọn -> sang B6

B6. Lưu trữ (chạy nền hoặc trực tiếp), ghi lịch sử & kiểm tra chất lượng sau nạp
    (app/api/routes.py:L306-L488; app/ingestion/state_machine.py:L63-L277;
     app/ingestion/incremental.py:L88-L180; app/evaluation/regression.py:L53-L132)
    IF background == True (chạy nền):
        -> Đẩy tác vụ kèm khóa chống chạy trùng vào hàng đợi, trả mã job_id
    ELSE IF persist_to_db == True (lưu trực tiếp vào CSDL):
        IF thiếu kết nối CSDL, lỗi tạo vector hoặc sai quyền tenant:
            -> Trả lỗi HTTP 400 / 403 / 503, không lưu dở dang
        ELSE:
            - Tạo vector, lưu vào PostgreSQL (theo quyền tenant), ghi sổ lịch sử và xóa cache cũ
            - Nếu là đợt cập nhật bộ tài liệu lớn: chạy kiểm tra hồi quy (run_regression_suite)
            IF kết quả kiểm tra bị tụt (passed_gate == False):
                -> Cảnh báo và chuyển [NGƯỜI DUYỆT #3: QA / Chủ sở hữu]
                   IF [NGƯỜI DUYỆT #3] chọn hoàn tác: -> Khôi phục phiên bản ổn định trước đó
                   ELSE ([NGƯỜI DUYỆT #3] ghi nhận lý do ngoại lệ): -> Giữ bản mới và lưu biên bản
            ELSE: hoàn tất nạp tài liệu
    ELSE (persist_to_db == False — chế độ xem trước):
        -> Bỏ qua ghi CSDL, trả trực tiếp danh sách đoạn văn bản đã cắt

OUTPUT: Phản hồi IngestResponse (tên tệp, số đoạn, mã tài liệu hoặc job_id) gửi người tải tệp;
        nhật ký xử lý và báo cáo kiểm tra chất lượng (nếu có) gửi người duyệt và quản trị.
```

---

## 3. Dự kiến mang lưu đồ sang Tuần 5 (Agent & MCP)

- **B1–B3**: Cho Agent tự chạy kiểm tra đầu vào và quét tệp (chỉ đọc, an toàn).
- **Các điểm `[NGƯỜI DUYỆT]` (B3, B4, B5, B6)**: Gắn cơ chế dừng chờ duyệt qua `DurableHitlWorkflowEngine` (`app/rag/workflows.py:L253-L376`) và công cụ `draft_verified_action` (`app/mcp/server.py:L60-L72`).
- **So sánh phiên bản (B5) & Kiểm tra hồi quy (B6)**: Dùng làm công cụ kiểm chứng ở bước `Observe` của vòng lặp Agent.

*(Hình sơ đồ kèm theo: `reports/week_04/evidence/ev_w4_03_flowchart_ingestion_hitl.png`)*
