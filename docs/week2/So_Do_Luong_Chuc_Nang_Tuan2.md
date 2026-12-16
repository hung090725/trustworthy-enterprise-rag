# TUẦN 2 – SƠ ĐỒ LUỒNG CHỨC NĂNG ĐÃ KIỂM CHỨNG (BÀI TẬP BẮT BUỘC 2)

- **Dự án:** Trustworthy Enterprise RAG Platform
- **Đối tượng học (Module):** `Document Ingestion & Chunking Module`
- **Chức năng phân tích:** `POST /api/v1/ingestion/upload` (luồng tải tệp `.txt`, làm sạch tiếng Việt và chia đoạn có chồng lấn)
- **Phương pháp kiểm chứng đã áp dụng (3/4 cách):**
  1. **Đối chiếu nguồn thật:** Mở trực tiếp `app/api/routes.py`, `app/ingestion/pipeline.py`, `app/ingestion/cleaner.py`, `app/ingestion/chunker.py`, `app/core/config.py`, `app/core/exceptions.py`, `main.py`.
  2. **Chạy thử thực tế:** `python -m pytest -v` (**34/34 PASSED** in `0.85s`) + gửi HTTP request trực tiếp tới `uvicorn` (`GET /docs` $\rightarrow$ `200`, `.pdf` $\rightarrow$ `415`, rỗng `0 byte` $\rightarrow$ `400`, toàn khoảng trắng $\rightarrow$ `400`, `../../` ở `/file` $\rightarrow$ `403`, `.txt` hợp lệ $\rightarrow$ `200`).
  3. **Hỏi chéo (Cross-check):** Dùng phiên QA & Code Reviewer độc lập đối chiếu từng dòng, phát hiện và sửa **2 điểm sai + 3 điểm chỉnh số dòng** từ bản tóm tắt Lượt 2 & 3 trước đó.

---

## 1. Sơ đồ Flowchart chuẩn Mermaid (`flowchart TD`)

```mermaid
flowchart TD
    S0["1. Client gửi HTTP POST /api/v1/ingestion/upload\n(file: UploadFile, chunk_size, chunk_overlap)\n[app/api/routes.py:106-123 | app/core/config.py:65-66]\n[Đã kiểm chứng]"]
    S1{"2. Kiểm tra cấu hình chunk\nvalidate_chunk_config()\n[app/api/routes.py:124 | app/ingestion/chunker.py:19-28]\n[Đã kiểm chứng]"}
    E422["HTTP 422 INVALID_CHUNK_CONFIG\n(InvalidChunkConfigError)\n[app/core/exceptions.py:47-51 | main.py:24-27]\n[Đã kiểm chứng]"]

    S2{"3. Chuẩn hóa tên file bằng Path.name\n& kiểm tra rỗng\n[app/api/routes.py:126-128]\n[Đã kiểm chứng]"}
    E400_NAME["HTTP 400 DOCUMENT_READ_ERROR\n(DocumentReadError: thiếu tên tệp)\n[app/core/exceptions.py:40-44 | main.py:24-27]\n[Đã kiểm chứng]"]

    S3{"4. Kiểm tra phần mở rộng (.txt)\ntheo settings.allowed_extensions\n[app/api/routes.py:130-134 | app/core/config.py:68]\n[Đã kiểm chứng]"}
    E415["HTTP 415 UNSUPPORTED_FORMAT\n(UnsupportedFormatError)\n[app/core/exceptions.py:33-37 | main.py:24-27]\n[Đã kiểm chứng]"]

    S4["5. NẠP TOÀN BỘ FILE VÀO RAM TRƯỚC\nraw_bytes = await file.read()\n[app/api/routes.py:136]\n[Đã kiểm chứng - Phát hiện thực tế]"]

    S5{"6. Kiểm tra rỗng 0 byte\nlen(raw_bytes) == 0\n[app/api/routes.py:137-138]\n[Đã kiểm chứng]"}
    E400_EMPTY1["HTTP 400 EMPTY_DOCUMENT\n(EmptyDocumentError: 0 bytes)\n[app/core/exceptions.py:26-30 | main.py:24-27]\n[Đã kiểm chứng]"]

    S6{"7. Kiểm tra giới hạn dung lượng (SAU khi đọc RAM)\nlen(raw_bytes) > settings.max_file_size_bytes\n[app/api/routes.py:140-143 | app/core/config.py:67]\n[Đã kiểm chứng]"}
    E400_SIZE["HTTP 400 DOCUMENT_READ_ERROR\n(DocumentReadError: quá dung lượng)\n[app/core/exceptions.py:40-44 | main.py:24-27]\n[Đã kiểm chứng]"]

    S7{"8. Giải mã chuỗi UTF-8-SIG (bóc BOM)\nraw_bytes.decode('utf-8-sig')\n[app/api/routes.py:145-148]\n[Đã kiểm chứng]"}
    E400_DEC["HTTP 400 DOCUMENT_READ_ERROR\n(DocumentReadError: lỗi UTF-8)\n[app/core/exceptions.py:40-44 | main.py:24-27]\n[Đã kiểm chứng]"]

    S8{"9. Pipeline.process_raw_text():\nKiểm tra config & chặn chuỗi chỉ chứa khoảng trắng\n[app/api/routes.py:150-156 | app/ingestion/pipeline.py:51-64]\n[Đã kiểm chứng]"}
    E400_WS["HTTP 400 EMPTY_DOCUMENT\n(EmptyDocumentError: toàn khoảng trắng)\n[app/core/exceptions.py:26-30 | main.py:24-27]\n[Đã kiểm chứng]"]

    S9["10. Làm sạch văn bản: clean_text()\n(NFC, CR/CRLF -> LF, gom space/tab, giới hạn \\n\\n)\n[app/ingestion/pipeline.py:66 | app/ingestion/cleaner.py:12-32]\n[Đã kiểm chứng]"]

    S10{"11. Kiểm tra rỗng sau khi làm sạch\nif not cleaned\n[app/ingestion/pipeline.py:67-68]\n[Đã kiểm chứng]"}
    E400_CLEAN["HTTP 400 EMPTY_DOCUMENT\n(EmptyDocumentError)\n[app/core/exceptions.py:26-30 | main.py:24-27]\n[Đã kiểm chứng]"]

    S11["12. Chia đoạn theo ký tự len(text): chunk_text()\n(lùi ranh giới từ) -> trả về list[TextChunk]\n[app/ingestion/pipeline.py:70-75 | app/ingestion/chunker.py:31-136]\n[Đã kiểm chứng]"]

    S12["13. Đóng gói IngestionResult & chuyển sang IngestResponse\n_to_ingest_response() -> HTTP 200 OK\n[app/ingestion/pipeline.py:77-85 | app/api/routes.py:28-47, 157 | app/api/schemas.py:6-13, 39-48]\n[Đã kiểm chứng]"]

    S0 --> S1
    S1 -- "Sai cấu hình / bool" --> E422
    S1 -- "Hợp lệ" --> S2
    S2 -- "Tên file rỗng" --> E400_NAME
    S2 -- "Có tên file" --> S3
    S3 -- "Không thuộc (.txt,)" --> E415
    S3 -- "Đúng .txt" --> S4
    S4 --> S5
    S5 -- "0 bytes" --> E400_EMPTY1
    S5 -- "> 0 bytes" --> S6
    S6 -- "Vượt max_file_size_bytes" --> E400_SIZE
    S6 -- "Đạt giới hạn" --> S7
    S7 -- "UnicodeDecodeError" --> E400_DEC
    S7 -- "Hợp lệ" --> S8
    S8 -- "Chỉ chứa khoảng trắng" --> E400_WS
    S8 -- "Có nội dung" --> S9
    S9 --> S10
    S10 -- "Rỗng sau clean" --> E400_CLEAN
    S10 -- "Hợp lệ" --> S11
    S11 --> S12
```

---

## 2. Sơ đồ dạng văn bản ASCII (đọc nhanh)

```text
[Client] POST /api/v1/ingestion/upload (file, chunk_size?, chunk_overlap?)
   │  [app/api/routes.py:106-123 | app/core/config.py:65-66] [Đã kiểm chứng]
   ▼
(1) validate_chunk_config() [routes.py:124 | chunker.py:19-28] [Đã kiểm chứng]
   ├─(Sai / bool / overlap >= size)──▶ HTTP 422 INVALID_CHUNK_CONFIG [exceptions.py:47-51 | main.py:24-27]
   ▼
(2) Chuẩn hóa tên file (Path.name) [routes.py:126-128] [Đã kiểm chứng]
   ├─(Tên rỗng)──────────────────────▶ HTTP 400 DOCUMENT_READ_ERROR [exceptions.py:40-44]
   ▼
(3) Kiểm tra đuôi mở rộng (.txt) [routes.py:130-134 | config.py:68] [Đã kiểm chứng]
   ├─(Sai định dạng, vd .pdf)────────▶ HTTP 415 UNSUPPORTED_FORMAT [exceptions.py:33-37]
   ▼
(4) raw_bytes = await file.read()  <-- LƯU Ý: Nạp toàn bộ vào RAM TRƯỚC [routes.py:136] [Đã kiểm chứng]
   ▼
(5) Kiểm tra rỗng 0 byte [routes.py:137-138] [Đã kiểm chứng]
   ├─(len == 0)──────────────────────▶ HTTP 400 EMPTY_DOCUMENT [exceptions.py:26-30]
   ▼
(6) Kiểm tra dung lượng tối đa (SAU bước đọc RAM) [routes.py:140-143 | config.py:67] [Đã kiểm chứng]
   ├─(> max_file_size_bytes)─────────▶ HTTP 400 DOCUMENT_READ_ERROR [exceptions.py:40-44]
   ▼
(7) Giải mã UTF-8-SIG (bóc BOM) [routes.py:145-148] [Đã kiểm chứng]
   ├─(UnicodeDecodeError)────────────▶ HTTP 400 DOCUMENT_READ_ERROR [exceptions.py:40-44]
   ▼
(8) IngestionPipeline.process_raw_text(): kiểm tra toàn khoảng trắng [routes.py:150-156 | pipeline.py:51-64] [Đã kiểm chứng]
   ├─(not raw_text.strip())──────────▶ HTTP 400 EMPTY_DOCUMENT [exceptions.py:26-30]
   ▼
(9) clean_text(): chuẩn hóa NFC, \r\n->\n, gom space/tab, \n{3,}->\n\n [pipeline.py:66 | cleaner.py:12-32] [Đã kiểm chứng]
   ▼
(10) Kiểm tra rỗng sau làm sạch [pipeline.py:67-68] [Đã kiểm chứng]
   ├─(not cleaned)───────────────────▶ HTTP 400 EMPTY_DOCUMENT [exceptions.py:26-30]
   ▼
(11) chunk_text(): cắt theo len(text), lùi ranh giới từ -> list[TextChunk] [pipeline.py:70-75 | chunker.py:31-136] [Đã kiểm chứng]
   ▼
(12) Đóng gói IngestionResult [pipeline.py:77-85] -> _to_ingest_response() [routes.py:28-47, 157 | schemas.py:6-13, 39-48]
   ▼
[Output] HTTP 200 OK (IngestResponse JSON kèm danh sách ChunkMetadataSchema) [Đã kiểm chứng]
```

---

## 3. Bảng tổng hợp các điểm đã đối chiếu & các chỗ sai đã sửa từ kiểm chứng chéo

| Hạng mục kiểm chứng | Mô tả sai / thiếu trước đó | Thực tế đã kiểm chứng trên code (`file:dòng`) & sửa lại | Trạng thái |
|---|---|---|---|
| **Đơn vị tính `chunk_size`** | Thường bị suy diễn nhầm sang đếm theo token của LLM. | Dùng độ dài ký tự `text_length = len(text)` (`chunker.py:86, 103`), không dùng tokenizer; kích thước đoạn `<= chunk_size` và overlap `>= chunk_overlap` do căn ranh giới từ (`chunker.py:31-65`). | Đã kiểm chứng & sửa |
| **Thứ tự đọc RAM vs kiểm tra dung lượng** | Dễ hiểu nhầm hệ thống chặn dung lượng trước khi nạp vào RAM. | Tại `/upload`, `raw_bytes = await file.read()` (`routes.py:136`) nạp toàn bộ tệp vào RAM **trước**, rồi `L140` mới kiểm tra `len(raw_bytes) > settings.max_file_size_bytes`. *(Khác với `/file` kiểm tra `stat().st_size` ở `loader.py:61, 68-71`)*. | Đã kiểm chứng & ghi chú |
| **Vị trí gọi `clean_text` & check rỗng sau clean** | Bản tóm tắt Lượt 2 từng ghi nhầm `clean_text` gọi ở `pipeline.py:66-68` và gộp check rỗng vào `clean_text`. | `clean_text()` chỉ được gọi tại `pipeline.py:66` (`cleaner.py:12-32`); bước `if not cleaned: raise EmptyDocumentError` nằm riêng trong `process_raw_text()` tại `pipeline.py:67-68`. | Đã kiểm chứng & sửa |
| **Kiểu trả về của `chunk_text()`** | Bản tóm tắt Lượt 2 từng ghi nhầm `chunk_text` trả `IngestionResult` (`pipeline.py:77-85`). | `chunk_text()` trả `list[TextChunk]` (`chunker.py:73, 136`); `IngestionPipeline.process_raw_text()` mới là hàm khởi tạo và trả `IngestionResult` (`pipeline.py:77-85`). | Đã kiểm chứng & sửa |
| **Số dòng nhánh chặn khoảng trắng** | Bản trước ghi gộp `pipeline.py:51-65` và `L63-68`. | Logic chặn khoảng trắng kết thúc tại `pipeline.py:64` (`L65` là dòng trống); tách riêng `L63-64` (trước clean) và `L67-68` (sau clean). | Đã kiểm chứng & sửa |
| **Nơi map Exception thành HTTP status** | Nếu chỉ đọc trong `app/`, không thấy nơi gắn HTTP handler. | `status_code` khai báo tại `app/core/exceptions.py:4-58`, còn handler thực sự chuyển thành HTTP JSON nằm tại `main.py:24-27`. Đã test thực tế trả đúng `415`, `400`, `403`, `200`. | Đã kiểm chứng bằng code & live HTTP |

### Checklist tự chấm — Bài tập Bắt buộc 2
- [x] Đã làm đúng yêu cầu của đề bài
- [x] Có minh chứng hoặc nguồn kiểm chứng đi kèm
- [x] Không chứa token, dữ liệu khách hàng hay thông tin cá nhân
