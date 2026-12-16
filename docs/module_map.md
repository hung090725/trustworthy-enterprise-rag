# Bản đồ Module & Bảng Thuật ngữ — Document Ingestion & Chunking Module

> **Mục đích:** Ngữ cảnh chuẩn (Module Map & Glossary) phục vụ đọc hiểu mã nguồn ở Tuần 2 và viết Skill ở Tuần 3 cho dự án **Trustworthy Enterprise RAG Platform**.  
> **Phạm vi xác minh:** Chỉ phản ánh các thành phần đã triển khai trong `app/`, `main.py` và `tests/`. Các thành phần như Embedding, Vector DB, Reranking, LLM Generation hiện **chưa có** trong mã nguồn (*Chưa rõ / Chưa triển khai*).

---

## 1. Bảng Bản đồ Module

| File | Lớp / Hàm chính | Trách nhiệm cốt lõi | Phụ thuộc vào file nào |
|---|---|---|---|
| [`main.py`](../main.py) | `create_app()`, `handle_ingestion_error()`, `handle_validation_error()`, `health_check()` | Khởi tạo FastAPI app, gắn exception handler chuẩn hóa `ErrorResponse`, đăng ký route `/health` và router ingestion. | `app/api/routes.py`, `app/api/schemas.py`, `app/core/config.py`, `app/core/exceptions.py` |
| [`app/core/config.py`](../app/core/config.py) | `Settings`, `get_settings()`, `_parse_int_env()`, `_parse_extensions_env()`, `settings` | Đọc biến môi trường (`.env` qua `python-dotenv` với giá trị fallback) vào dataclass `frozen=True`. | Không phụ thuộc file nội bộ (dùng `dotenv`, `os`, `pathlib`, `dataclasses`) |
| [`app/core/exceptions.py`](../app/core/exceptions.py) | `DocumentIngestionError` và 6 lớp con (`DocumentNotFoundError`, `EmptyDocumentError`, `UnsupportedFormatError`, `DocumentReadError`, `InvalidChunkConfigError`, `AccessDeniedPathError`) | Định nghĩa lỗi nghiệp vụ kèm `error_code` và HTTP `status_code` (`400`, `403`, `404`, `415`, `422`). | Không phụ thuộc file nội bộ |
| [`app/ingestion/loader.py`](../app/ingestion/loader.py) | `LoadedDocument`, `BaseDocumentLoader`, `TextDocumentLoader`, `DocumentLoaderFactory`, `load_document()` | Kiểm tra tồn tại, file thường, đuôi `.txt`, dung lượng (`max_file_size_bytes`), đọc `utf-8-sig` (bóc BOM) và chặn file rỗng/toàn khoảng trắng. | `app/core/config.py`, `app/core/exceptions.py` |
| [`app/ingestion/cleaner.py`](../app/ingestion/cleaner.py) | `clean_text()` | Chuẩn hóa Unicode `NFC`, đổi `\r\n`/`\r` sang `\n`, gộp khoảng trắng/tab ngang từng dòng, giới hạn tối đa 1 dòng trống (`\n\n`). | Không phụ thuộc file nội bộ |
| [`app/ingestion/chunker.py`](../app/ingestion/chunker.py) | `TextChunk`, `validate_chunk_config()`, `_find_word_boundary_end()`, `_find_word_boundary_next_start()`, `chunk_text()` | Kiểm tra cấu hình (`chunk_size > 0`, `0 <= chunk_overlap < chunk_size`, chặn `bool`); cắt văn bản theo ký tự có lùi ranh giới từ và gắn `start_position`/`end_position`. | `app/core/exceptions.py` |
| [`app/ingestion/pipeline.py`](../app/ingestion/pipeline.py) | `IngestionResult`, `IngestionPipeline` (`process_file()`, `process_raw_text()`) | Điều phối luồng `Loader -> Cleaner -> Chunker`, áp dụng cấu hình mặc định từ `settings` và đóng gói kết quả. | `app/core/config.py`, `app/core/exceptions.py`, `app/ingestion/loader.py`, `app/ingestion/cleaner.py`, `app/ingestion/chunker.py` |
| [`app/api/schemas.py`](../app/api/schemas.py) | `ChunkMetadataSchema`, `IngestFileRequest`, `IngestTextRequest`, `IngestResponse`, `DocumentListResponse`, `HealthResponse`, `ErrorResponse` | Định nghĩa schema request/response và validate dữ liệu đầu vào/ra bằng Pydantic. | Không phụ thuộc file nội bộ |
| [`app/api/routes.py`](../app/api/routes.py) | `_resolve_safe_document_path()`, `_to_ingest_response()`, `list_available_documents()`, `ingest_document_file()`, `upload_and_ingest_document()`, `ingest_raw_text()` | Mở 4 endpoint `/api/v1/ingestion/*`; chống Path Traversal (`is_relative_to`) tại `/file`; xử lý upload `.txt` và gọi `IngestionPipeline`. | `app/core/config.py`, `app/core/exceptions.py`, `app/api/schemas.py`, `app/ingestion/chunker.py`, `app/ingestion/pipeline.py` |
| [`tests/test_loader.py`](../tests/test_loader.py) | 9 hàm `test_*` | Kiểm thử đọc `.txt` tiếng Việt, xử lý UTF-8 BOM, thiếu file, rỗng, toàn khoảng trắng, sai đuôi `.pdf`, lỗi decode, thư mục và quá dung lượng. | `app/core/exceptions.py`, `app/ingestion/loader.py` |
| [`tests/test_cleaner.py`](../tests/test_cleaner.py) | 4 hàm `test_*` | Kiểm thử chuẩn hóa khoảng trắng/`\r\n`, gộp dòng trống, chuẩn hóa `NFD -> NFC` tiếng Việt và chuỗi rỗng. | `app/ingestion/cleaner.py` |
| [`tests/test_chunker.py`](../tests/test_chunker.py) | 12 test cases (5 hàm + 7 tham số `parametrize`) | Kiểm thử văn bản ngắn/dài/rỗng, khớp nội dung overlap giữa 2 chunk, chuỗi không khoảng trắng và 7 ca cấu hình lỗi. | `app/core/exceptions.py`, `app/ingestion/chunker.py` |
| [`tests/test_api.py`](../tests/test_api.py) | 9 hàm `test_*` | Kiểm thử tích hợp HTTP qua `TestClient`: `/health`, `/documents`, `/file` (200/404/403/400/422), `/upload` (200/415), `/text` (200/400). | `main.py`, `app/api/routes.py`, `app/core/config.py` |

---

## 2. Bảng Thuật ngữ (8 thuật ngữ sát code nhất)

| STT | Thuật ngữ | Định nghĩa theo đúng code hiện tại | File / dòng minh chứng |
|---|---|---|---|
| 1 | `LoadedDocument` | Dataclass bất biến chứa dữ liệu thô vừa đọc từ đĩa: `source_file` (chỉ tên tệp), `file_extension`, `content` (đã giải mã `utf-8-sig`), `size_bytes`. | [`app/ingestion/loader.py`](../app/ingestion/loader.py#L16-L24), [`L86-L91`](../app/ingestion/loader.py#L86-L91) |
| 2 | `DocumentLoaderFactory` | Bộ ánh xạ phần mở rộng tệp (`.txt`) sang lớp loader kế thừa `BaseDocumentLoader`; mặc định chỉ đăng ký `TextDocumentLoader`. | [`app/ingestion/loader.py`](../app/ingestion/loader.py#L94-L116) |
| 3 | `NFC Normalization` | Bước chuẩn hóa bảng mã Unicode tiếng Việt về dạng dựng sẵn (`NFC`) trong `clean_text()` trước khi chia đoạn. | [`app/ingestion/cleaner.py`](../app/ingestion/cleaner.py#L25) |
| 4 | `TextChunk` | Dataclass bất biến đại diện cho 1 đoạn văn bản sau khi cắt, gồm `source_file`, `chunk_index`, `content`, `start_position`, `end_position`. | [`app/ingestion/chunker.py`](../app/ingestion/chunker.py#L8-L16) |
| 5 | `Word-Boundary Chunking` | Cơ chế cắt theo số ký tự `len(text)` (không dùng LLM tokenizer) nhưng lùi `end` về khoảng trắng gần nhất và căn `next_start` về đầu từ để tránh cắt đôi từ. | [`app/ingestion/chunker.py`](../app/ingestion/chunker.py#L31-L65), [`L86-L135`](../app/ingestion/chunker.py#L86-L135) |
| 6 | `IngestionPipeline` | Lớp điều phối thống nhất luồng `Loader -> Cleaner -> Chunker` (qua `process_file` và `process_raw_text`) trả về `IngestionResult`. | [`app/ingestion/pipeline.py`](../app/ingestion/pipeline.py#L13-L85) |
| 7 | `Safe Path Resolution` | Cơ chế chặn Path Traversal tại API `/file`: `resolve()` đường dẫn yêu cầu và kiểm tra `candidate.is_relative_to(base_dir)`, vi phạm ném `AccessDeniedPathError` (HTTP `403`). | [`app/api/routes.py`](../app/api/routes.py#L50-L60) |
| 8 | `ErrorResponse` | Cấu trúc JSON lỗi thống nhất (`error_code`, `message`, `detail`) do 2 global exception handler trong `main.py` trả về cho mọi lỗi domain và validation. | [`app/api/schemas.py`](../app/api/schemas.py#L67-L72), [`main.py`](../main.py#L24-L40) |
