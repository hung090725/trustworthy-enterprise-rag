# Phạm vi Tuần 1 – Document Ingestion & Chunking Module

> **Lưu ý:** Đây là tài liệu học tập dự thảo cho Tuần 1 trong chương trình thực tập 12 tuần xây dựng **Trustworthy Enterprise AI Knowledge Intelligence Platform**.

---

## 1. Mục tiêu Tuần 1
Xây dựng hoàn chỉnh, chạy được và kiểm chứng được **module nền tảng đầu tiên** của hệ thống RAG doanh nghiệp: tiếp nhận tài liệu văn bản tiếng Việt, làm sạch dữ liệu chuẩn xác, chia đoạn có chồng lấn (overlap) kèm metadata truy vết vị trí nguồn, cung cấp API chuẩn hóa và kiểm thử tự động bằng Pytest.

---

## 2. Phạm vi trong Tuần 1 (In-Scope)

| Thành phần | Đầu vào (Input) | Đầu ra (Output) | Trạng thái |
|------------|-----------------|-----------------|------------|
| **Document Loader** | Đường dẫn file `.txt` UTF-8 hoặc file tải lên qua API | `LoadedDocument` (`source_file`, `content`, `size_bytes`) | Đã triển khai |
| **Text Cleaning** | Chuỗi văn bản thô (có thể chứa `\r\n`, tab, nhiều khoảng trắng, NFD) | Chuỗi `cleaned_text` chuẩn NFC, gọn dòng trống, giữ nguyên tiếng Việt | Đã triển khai |
| **Text Chunking** | `cleaned_text`, `chunk_size`, `chunk_overlap` | Danh sách `TextChunk` theo đúng thứ tự kèm `start_position`, `end_position` | Đã triển khai |
| **Backend API** | HTTP requests (`/health`, `/documents`, `/file`, `/upload`, `/text`) | JSON `IngestResponse` hoặc `ErrorResponse` chuẩn hóa | Đã triển khai |
| **Mock Data** | Dữ liệu tự tạo cho doanh nghiệp giả lập ABC Corporation | 5 file `.txt` tiếng Việt hoàn toàn giả lập | Đã triển khai |
| **Automated Tests** | Unit tests & API tests với Pytest | Báo cáo PASS/FAIL thực tế | Đã triển khai |

---

## 3. Giới hạn & Các phần chưa triển khai trong Tuần 1 (Out-of-Scope)
Theo đúng kế hoạch phân kỳ 12 tuần, các thành phần sau **chưa triển khai** ở Tuần 1:
- Trình đọc định dạng **PDF** và **DOCX** (đã thiết kế sẵn `BaseDocumentLoader` và `DocumentLoaderFactory` để gắn thêm ở các tuần sau).
- **Embedding** (biến đổi văn bản thành vector).
- **Vector Database** (FAISS, Qdrant, pgvector, v.v.).
- **Reranking** và **Hybrid Search**.
- **LLM Generation**, trích dẫn tự động và chống hallucination đầu ra.
- **RBAC nâng cao trên Vector Store**, **Agent**, **MCP**, **Fine-tuning**.
- **Production deployment** (Docker, CI/CD, TLS, giám sát tải cao).

---

## 4. Rủi ro & Giả định kỹ thuật hiện tại
- Văn bản đầu vào ở dạng `.txt` phải được mã hóa theo chuẩn **UTF-8** (có hoặc không có BOM); các bảng mã cũ như Windows-1258/CP1252 sẽ bị từ chối với lỗi `400 DOCUMENT_READ_ERROR` để tránh sai lệch ký tự tiếng Việt âm thầm.
- `start_position` và `end_position` được tính trên **văn bản đã làm sạch** (`cleaned_text`) nhằm đảm bảo nhất quán tuyệt đối với `chunk.content`.
