# Luồng xử lý dữ liệu (Data Flow)

Tài liệu này mô tả chi tiết đường đi của dữ liệu từ lúc tiếp nhận đến khi trả về danh sách các đoạn (chunks) kèm metadata.

---

## 1. Sơ đồ tuần tự (Sequence Diagram)

```mermaid
sequenceDiagram
    actor User as Client / Tester
    participant API as FastAPI Route (routes.py)
    participant Pipe as IngestionPipeline (pipeline.py)
    participant Loader as TextDocumentLoader (loader.py)
    participant Cleaner as clean_text (cleaner.py)
    participant Chunker as chunk_text (chunker.py)

    User->>API: POST /api/v1/ingestion/file {file_path, chunk_size, chunk_overlap}
    API->>API: _resolve_safe_document_path() (Kiểm tra Path Traversal)
    API->>Pipe: process_file(safe_path, chunk_size, chunk_overlap)
    Pipe->>Chunker: validate_chunk_config(chunk_size, chunk_overlap)
    Pipe->>Loader: load_document(safe_path)
    Loader-->>Pipe: LoadedDocument(source_file, content, size_bytes)
    Pipe->>Cleaner: clean_text(loaded.content)
    Cleaner-->>Pipe: cleaned_text (NFC, chuẩn khoảng trắng)
    Pipe->>Chunker: chunk_text(cleaned_text, source_file, chunk_size, chunk_overlap)
    Chunker-->>Pipe: list[TextChunk]
    Pipe-->>API: IngestionResult
    API-->>User: 200 OK IngestResponse (JSON kèm metadata từng chunk)
```

---

## 2. Chi tiết từng bước biến đổi dữ liệu

### Bước 1: Tiếp nhận & Kiểm tra an toàn đầu vào
- **Đầu vào:** Tên file tương đối trong `data_dir` (qua `/file`), file `.txt` tải lên (qua `/upload`), hoặc chuỗi text (qua `/text`), cùng cặp tham số tùy chọn `chunk_size`, `chunk_overlap`.
- **Kiểm tra an toàn:**
  - Nếu dùng `/file`: đường dẫn được `resolve()` và đối chiếu `is_relative_to(settings.data_dir.resolve())`. Nếu vượt ra ngoài thư mục cho phép -> trả `403 ACCESS_DENIED_PATH`.
  - Tham số `chunk_size` và `chunk_overlap` được xác thực trước khi đọc/chia đoạn -> sai quy tắc trả `422 INVALID_CHUNK_CONFIG`.

### Bước 2: Đọc tài liệu (`loader.py`)
- Kiểm tra sự tồn tại (`404 DOCUMENT_NOT_FOUND`), kiểm tra là tệp thường, kiểm tra phần mở rộng `.txt` (`415 UNSUPPORTED_FORMAT`), kiểm tra kích thước `0 < size <= max_file_size_bytes`, đọc nội dung bằng `utf-8-sig` (tự loại bỏ UTF-8 BOM nếu có) và kiểm tra không chỉ toàn khoảng trắng (`400 EMPTY_DOCUMENT`).
- **Đầu ra bước này:** `LoadedDocument` chứa `source_file` (chỉ lấy tên file, không lộ đường dẫn tuyệt đối nội bộ), `file_extension`, `content`, `size_bytes`.

### Bước 3: Làm sạch & Chuẩn hóa (`cleaner.py`)
- Chuẩn hóa Unicode sang `NFC` để tránh lỗi tách dấu tiếng Việt khi so khớp hay đếm vị trí ký tự.
- Quy đổi ký tự xuống dòng Windows (`\r\n`) và `\r` về `\n`.
- Trên từng dòng: thu gọn nhiều khoảng trắng/tab liên tiếp thành 1 dấu cách và xóa khoảng trắng đầu/cuối dòng.
- Thu gọn 3+ ký tự xuống dòng liên tiếp thành `\n\n` để giữ phân tách đoạn văn rõ ràng.
- **Đầu ra bước này:** Chuỗi `cleaned_text` giữ nguyên nội dung tiếng Việt có ý nghĩa.

### Bước 4: Chia đoạn & Gắn Metadata (`chunker.py`)
- Nếu `len(cleaned_text) <= chunk_size`: tạo 1 chunk duy nhất với `chunk_index=0`, `start_position=0`, `end_position=len(cleaned_text)`.
- Nếu dài hơn `chunk_size`:
  - Tìm điểm kết thúc ưu tiên ranh giới khoảng trắng để hạn chế cắt đôi từ.
  - Tính `next_start` lùi lại khoảng `chunk_overlap` (và căn đầu từ hợp lý nhưng luôn đảm bảo `next_start > start` để tiến trình luôn tiến tới).
- **Đầu ra mỗi chunk:** `TextChunk(source_file, chunk_index, content, start_position, end_position)` thỏa mãn `cleaned_text[start_position:end_position] == content`.

### Bước 5: Đóng gói phản hồi API (`routes.py`)
- Chuyển đổi `IngestionResult` thành JSON `IngestResponse` gồm thống kê (`original_char_count`, `cleaned_char_count`, `total_chunks`) và danh sách `chunks`.
- Nếu có lỗi nghiệp vụ ở bất kỳ bước nào, Global Exception Handler trả về cấu trúc thống nhất `ErrorResponse(error_code, message, detail)`.
