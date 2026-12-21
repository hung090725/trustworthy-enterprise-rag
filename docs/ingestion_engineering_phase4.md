# GIAI ĐOẠN 4 – DOCUMENT INGESTION ENGINEERING

## 1. Pipeline Đầy đủ (12 Bước)

`Upload (streaming 64KB) → Validate (extension/size/filename) → Security Scan (magic bytes, executable guard, zip-bomb) → Parse (TXT/MD/HTML/CSV/PDF/DOCX) → Clean (NFC, LF, whitespace) → Normalize → Extract Metadata → Chunk (fixed/recursive/structure-aware) → Generate Embedding (768d) → Persist (1 ACID transaction: Document + Version + Chunks + Embeddings + Grants + IngestionJob + AuditLog) → Verify → Complete.`

## 2. Ma trận Định dạng Hỗ trợ

| Định dạng | Trạng thái | Parser / Kiểm soát bảo mật |
|---|---|---|
| `.txt` | `DONE` | UTF-8-SIG, chặn null byte & chữ ký thực thi |
| `.md` | `DONE` | UTF-8-SIG, bảo toàn heading `#`..`####` cho `section` metadata |
| `.html`, `.htm` | `DONE` | `html.parser` (stdlib): loại bỏ `<script>`, `<style>`, `<noscript>`, không thực thi nội dung |
| `.csv` | `DONE` | `csv` (stdlib): bảo toàn dòng tiêu đề & cấu trúc bảng |
| `.pdf` | `DONE` | `pypdf`: kiểm tra magic bytes `%PDF-`, giới hạn `DEFAULT_MAX_PDF_PAGES=200`, gắn marker `[[PAGE:N]]` |
| `.docx` | `DONE` | `python-docx`: kiểm tra `PK\x03\x04` + `check_zip_archive_safety()` chống **ZIP/Archive Bomb & Zip-Slip**, bảo toàn heading + bảng |
| `.xlsx` | `DEFERRED` | Chưa triển khai do chưa cài `openpyxl` (tuân thủ nguyên tắc không tự cài thêm dependency không cần thiết) |

## 3. Kiểm soát Tài liệu & Bảo mật (`app/ingestion/security_scan.py`)

- **Streaming upload (`app/api/routes.py`):** Đọc theo chunk **`64 KB`**, dừng sớm trả HTTP `413` trước khi nạp hết file lớn vào RAM.
- **Không tin tên file client (`sanitize_filename()`):** Loại bỏ đường dẫn Windows/POSIX, ký tự điều khiển, `\x00`, `.`, `..`, giới hạn 255 ký tự.
- **Kiểm tra chữ ký file thật (`verify_file_signature()`):** Chặn file thực thi (`MZ`, `ELF`, `Mach-O`), kiểm `%PDF-`, `PK\x03\x04`, và chặn byte `NUL` trong text file.
- **Chống Archive Bomb (`check_zip_archive_safety()`):** Giới hạn số entry (`2000`), tổng dung lượng giải nén (`50 MB`), tỷ lệ nén (`100x`), và chặn **Zip-Slip** (`..` trong tên entry).
- **Giới hạn tài nguyên parser:** `MAX_PDF_PAGES=200`, `MAX_EXTRACTED_CHARS=2_000_000`.
- **Không lưu file tùy tiện ngoài storage directory:** `_resolve_safe_document_path()` + `_enforce_allowed_dir()`.

## 4. Chunking & Nhất quán Phiên bản

- `chunk_text()` giữ tương thích ngược tuyệt đối cho mọi bài kiểm thử Tuần 1–2.
- `chunk_structured_document()` bổ sung `content_sha256`, `section` (heading Markdown/DOCX), `page_number` (PDF `[[PAGE:N]]`), và chiến lược `fixed` / `recursive` / `structure_aware`.
- `DocumentRepository.save_ingested_document()` ghi **nguyên tử trong 1 transaction**: `Document` → `DocumentVersion` (`version_id`) → `DocumentChunk` (liên kết `version_id` + metadata đầy đủ) → `ChunkEmbedding` (`embeddings`) → `DocumentAccessGrant` → `IngestionJob` → `AuditLog`. Không bao giờ để chunk và embedding lệch phiên bản.
