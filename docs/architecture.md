# Kiến trúc Module Document Ingestion & Chunking (Tuần 1)

> **Lưu ý:** Tài liệu mô tả kiến trúc của module đầu tiên trong dự án học tập **Trustworthy Enterprise RAG Platform**.

---

## 1. Sơ đồ kiến trúc tổng quan

```mermaid
flowchart TB
    Client["Client / Swagger UI / Pytest TestClient"] --> API["FastAPI Layer (main.py & app/api/)"]

    subgraph APILayer["API & Validation Layer (app/api/)"]
        API --> Routes["routes.py (Endpoints + Path Safety)"]
        Routes --> Schemas["schemas.py (Pydantic v2 Validation)"]
        API --> ErrHandler["Global Exception Handlers (main.py)"]
    end

    Routes --> Pipeline["IngestionPipeline (app/ingestion/pipeline.py)"]

    subgraph CorePipeline["Document Ingestion & Chunking (app/ingestion/)"]
        Pipeline --> Factory["DocumentLoaderFactory (loader.py)"]
        Factory --> TxtLoader["TextDocumentLoader (.txt UTF-8)"]
        Factory -. "Mở rộng tuần sau" .-> FutureLoaders["PdfLoader / DocxLoader"]
        Pipeline --> Cleaner["clean_text() (cleaner.py)"]
        Pipeline --> Chunker["chunk_text() (chunker.py)"]
    end

    subgraph ConfigCore["Core & Security Boundaries (app/core/)"]
        Config["config.py (.env Settings)"] --> Routes
        Config --> Pipeline
        Exceptions["exceptions.py (Domain Errors)"] --> CorePipeline
        Exceptions --> ErrHandler
    end

    TxtLoader --> MockData[("data/mock_documents/*.txt")]
```

---

## 2. Giải thích các thành phần

### 2.1. Lớp Core (`app/core/`)
- **`config.py`**: Đọc cấu hình từ biến môi trường (`.env` qua `python-dotenv`) vào dataclass bất biến `Settings` (`data_dir`, `default_chunk_size`, `default_chunk_overlap`, `max_file_size_bytes`, `allowed_extensions`). Tránh hardcode tham số vận hành.
- **`exceptions.py`**: Định nghĩa hệ thống ngoại lệ có `error_code` và `status_code` HTTP rõ ràng (`DocumentNotFoundError` 404, `EmptyDocumentError` 400, `UnsupportedFormatError` 415, `DocumentReadError` 400, `InvalidChunkConfigError` 422, `AccessDeniedPathError` 403).

### 2.2. Lớp Ingestion (`app/ingestion/`)
- **`loader.py`**:
  - Thiết kế theo giao diện trừu tượng `BaseDocumentLoader` và `DocumentLoaderFactory`. Tuần 1 cài đặt `TextDocumentLoader` hỗ trợ `.txt` mã hóa UTF-8 (tự xử lý UTF-8 BOM), kiểm tra file tồn tại, file rỗng, kích thước tối đa và định dạng hợp lệ.
  - Ở các tuần sau, chỉ cần thêm `PdfDocumentLoader` hoặc `DocxDocumentLoader` kế thừa `BaseDocumentLoader` và đăng ký vào `DocumentLoaderFactory` mà không phải thay đổi logic pipeline hay chunker.
- **`cleaner.py`**:
  - Hàm `clean_text()` chuẩn hóa Unicode về dạng `NFC` (giữ nhất quán dấu tiếng Việt), đổi `\r\n`/`\r` thành `\n`, thu gọn khoảng trắng ngang dư thừa trên từng dòng và giới hạn số dòng trống liên tiếp.
- **`chunker.py`**:
  - Hàm `validate_chunk_config()` kiểm tra chặt `chunk_size > 0`, `0 <= chunk_overlap < chunk_size`, loại trừ giá trị kiểu `bool`.
  - Hàm `chunk_text()` chia văn bản theo cửa sổ trượt ưu tiên ngắt ở ranh giới từ (khoảng trắng) để không làm rách từ tiếng Việt, đồng thời bảo toàn bất biến `cleaned_text[start_position:end_position] == content`.
- **`pipeline.py`**:
  - Lớp `IngestionPipeline` điều phối thống nhất luồng `Loader -> Cleaner -> Chunker` (cho cả đầu vào từ file trên đĩa hoặc text upload/inline) để tránh trùng lặp logic.

### 2.3. Lớp API (`app/api/` & `main.py`)
- **`schemas.py`**: Định nghĩa cấu trúc vào/ra rõ ràng với Pydantic v2 (`IngestFileRequest`, `IngestTextRequest`, `IngestResponse`, `ChunkMetadataSchema`, `ErrorResponse`).
- **`routes.py`**:
  - `_resolve_safe_document_path()` khóa chặt đường dẫn yêu cầu trong `settings.data_dir` nhằm ngăn chặn lỗi Path Traversal (`../`).
  - Cung cấp endpoint đọc file theo danh mục (`/file`), tải file lên (`/upload`), xử lý văn bản trực tiếp (`/text`) và liệt kê tài liệu (`/documents`).
- **`main.py`**: Khởi tạo FastAPI, gắn Global Exception Handlers trả về JSON lỗi đồng nhất theo `ErrorResponse`.
