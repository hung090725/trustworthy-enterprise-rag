# Document Ingestion Engineering & State Machine (Phase 3)

## 1. Định dạng Tài liệu Hỗ trợ & Đánh giá

| Định dạng | Trạng thái | Parser & Bảo vệ | Metadata trích xuất |
|---|---|---|---|
| `.txt`, `.md` | `VERIFIED` | `utf-8-sig` strict decode, chặn magic bytes giả mạo, NFC normalize | `source_file`, `section` (heading Markdown), `chunk_index`, `start/end_position` |
| `.html`, `.htm` | `VERIFIED` | `_SafeTextHTMLParser` loại bỏ `<script>`, `<style>`, `<svg>`, giữ heading & bảng | `source_file`, `section`, `chunk_index`, `start/end_position` |
| `.csv` | `VERIFIED` | `csv.reader`, chuẩn hóa dạng bảng ngăn cách `\|` | `source_file`, `chunk_index`, `start/end_position` |
| `.pdf` | `VERIFIED` | `pypdf.PdfReader`, giới hạn số trang (`DEFAULT_MAX_PDF_PAGES`), chèn `[[PAGE:N]]` | `source_file`, `page_number`, `chunk_index`, `start/end_position` |
| `.docx` | `VERIFIED` | `python-docx`, kiểm tra ZIP bomb ratio, giữ heading & bảng | `source_file`, `section`, `chunk_index`, `start/end_position` |
| `.xlsx` | `VERIFIED` | `openpyxl` (`read_only=True`, `finally: wb.close()`), kiểm tra ZIP bomb | `source_file`, `section` (tên sheet), `chunk_index`, `start/end_position` |
| Scanned PDF (OCR) | `NOT IMPLEMENTED` | Chưa tích hợp pipeline OCR; PDF ảnh không có lớp text trả về `400 EmptyDocumentError` (không tuyên bố hỗ trợ OCR khi chưa kiểm thử) | — |

## 2. Đánh giá Chiến lược Chunking (`app/ingestion/chunker.py`)
- **`fixed` (`chunk_text`):** Cắt theo kích thước cố định có overlap tại ranh giới từ (`TextChunk`), đảm bảo bất biến `text[start:end] == content`. Phù hợp văn bản phẳng tốc độ cao.
- **`recursive` (`chunk_structured_document`):** Tách đệ quy theo đoạn (`\n\n`) → dòng (`\n`) → câu → từ, giữ nguyên ngữ cảnh đoạn văn.
- **`structure_aware` (`chunk_structured_document`):** Bảo toàn ranh giới heading (`#`, `##`), bảng Markdown/CSV và đánh dấu `[[PAGE:N]]` để giữ `section` và `page_number` trong `document_chunks`.
- **Semantic chunking:** Không bật mặc định vì benchmark thực nghiệm (`benchmark_perf_and_cost.py`) cho thấy `structure_aware`/`fixed` (`chunk_size=500, overlap=100`) đã đạt `Recall@3=1.0`, `MRR=1.0` với chi phí embedding tối ưu.

## 3. Ingestion State Machine & Reliability (`app/ingestion/state_machine.py`)

```mermaid
stateDiagram-v2
    [*] --> queued: enqueue(idempotency_key)
    queued --> running: start worker
    queued --> cancelled: cancel()
    running --> completed: all chunks persisted
    running --> failed: error + checkpoint(processed_chunks)
    running --> cancelled: cancel()
    failed --> queued: retry() [attempt < max_retries]
    failed --> dead_letter: attempt >= max_retries
    failed --> cancelled: cancel()
    dead_letter --> queued: manual replay
    completed --> [*]
    cancelled --> [*]
```

- **Không dùng distributed queue dư thừa:** Sử dụng `IngestionJobManager` in-process kết hợp `ThreadPoolExecutor(max_workers=2)`, khóa `threading.Lock`, `idempotency_key` chống trùng job theo `(tenant_id, idempotency_key)`, giới hạn `max_retries=3`, checkpoint `processed_chunks` và `get_metrics()` theo dõi trạng thái.
