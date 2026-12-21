# Trustworthy Enterprise RAG Platform

> **Nền tảng AI tri thức doanh nghiệp có kiểm chứng, bảo mật và đánh giá chất lượng**  
> Lộ trình thực tập **AI Engineering (12 Tuần)** · Track: **Backend – AI Engineering** · Ngôn ngữ: **Python 3.11+ / FastAPI / Pydantic / Pytest**

---

## Tổng quan dự án

**Trustworthy Enterprise RAG Platform** hướng tới xây dựng hệ thống tri thức doanh nghiệp (Enterprise Knowledge Intelligence) đảm bảo 4 trụ cột: **trích xuất tri thức chính xác (Grounded RAG)**, **kiểm soát ranh giới an toàn dữ liệu (Security & Privacy)**, **hạn chế ảo giác AI (Anti-Hallucination)** và **khả năng kiểm chứng mã nguồn (Verifiability)**.

Hiện tại, dự án đã hoàn thiện **Giai đoạn Tuần 1 & Tuần 2** trên đối tượng học trọng tâm là **`Document Ingestion & Chunking Module`** — lớp nền tảng chịu trách nhiệm tiếp nhận tài liệu `.txt`, làm sạch tiếng Việt chuẩn Unicode NFC, chia đoạn có chồng lấn (`chunk_overlap`) kèm metadata vị trí chính xác và phục vụ qua REST API với đầy đủ test tự động và hồ sơ kiểm chứng mã nguồn.

### Tiến độ lộ trình 12 tuần

| Giai đoạn | Trọng tâm kỹ thuật | Trạng thái | Tài liệu / Minh chứng |
|---|---|---|---|
| **Tuần 1** | Khởi tạo **Document Ingestion & Chunking Module** (FastAPI + Pytest), dữ liệu giả lập ABC Corporation, kiểm chứng 5 nhận định AI & bảng phân loại an toàn dữ liệu | Hoàn thành (`34/34` tests pass) | [`reports/week_01/`](reports/week_01/) · [`docs/week1_ai_verification.md`](docs/week1_ai_verification.md) |
| **Tuần 2** | Chuẩn hóa **System Rules**, dựng **Module Map & Glossary**, thực hành 3 cấp độ Prompt, đọc hiểu 3 lượt + kiểm chứng chéo 3 cách, vẽ **Flowchart gắn thẻ `[file:dòng]`** & hoàn thiện **Bộ 5 Prompt mẫu** | Hoàn thành (`Word .docx` + live probe) | [`reports/week_02/`](reports/week_02/) · [`docs/week2/`](docs/week2/) |
| **Tuần 3–12** | Context Engineering & Agent Skills, mở rộng PDF/DOCX, Embedding, Vector DB, Reranking, Grounded LLM Generation & Evaluation | Đang lên kế hoạch | [`docs/week1_scope.md`](docs/week1_scope.md) |

---

## Kiến trúc & Chức năng đã triển khai

Luồng xử lý dữ liệu xuyên suốt từ API đến dữ liệu đầu ra:

```text
HTTP Request (FastAPI Routes)
   │
   ▼
[1] Document Loader   ──► Kiểm tra Path Traversal (nếu đọc từ DATA_DIR), đuôi .txt,
   │                      giới hạn dung lượng (mặc định 5 MB), rỗng & giải mã utf-8-sig
   ▼
[2] Text Cleaner      ──► Chuẩn hóa Unicode NFC (tiếng Việt), thống nhất xuống dòng LF,
   │                      thu gọn khoảng trắng thừa & giới hạn tối đa 1 dòng trống liên tiếp
   ▼
[3] Text Chunker      ──► Kiểm tra chunk_size / chunk_overlap, cắt đoạn tôn trọng ranh giới từ,
   │                      gắn metadata: source_file, chunk_index, content, start_position, end_position
   ▼
IngestResponse (JSON) / ErrorResponse (400 · 403 · 404 · 415 · 422)
```

### Điểm nhấn kỹ thuật & Bảo mật
- **Kiến trúc tách lớp rõ ràng:** Tách biệt `API` ([`app/api/`](app/api/)), `Pipeline & Ingestion Core` ([`app/ingestion/`](app/ingestion/)) và `Configuration & Exceptions` ([`app/core/`](app/core/)).
- **Thiết kế sẵn sàng mở rộng:** `BaseDocumentLoader` và `DocumentLoaderFactory` trong [`app/ingestion/loader.py`](app/ingestion/loader.py) cho phép bổ sung parser `.pdf`, `.docx` ở các tuần sau mà không phá vỡ luồng `IngestionPipeline`.
- **Kiểm soát an toàn đầu vào:** Chặn tấn công Path Traversal (`../`) qua `_resolve_safe_document_path()` trả HTTP `403`, kiểm tra định dạng được phép trả HTTP `415`, validate kích thước tối đa (`MAX_FILE_SIZE_BYTES`), tách cấu hình khỏi mã nguồn qua `.env`.
- **Không dùng dữ liệu thật / không lộ bí mật:** Toàn bộ thử nghiệm dùng 5 tài liệu giả lập của doanh nghiệp **ABC Corporation** trong [`data/mock_documents/`](data/mock_documents/).

### Tiêu chuẩn kiểm chứng & Chống mất điểm kỹ thuật
Áp dụng chặt chẽ bộ quy tắc tại [`docs/ai_engineer_rules.md`](docs/ai_engineer_rules.md) nhằm loại bỏ hoàn toàn các lỗi phổ biến khi làm việc với AI:
- **Bằng chứng tới từng dòng code:** Mọi phát biểu kỹ thuật đều gắn `[tên_file:dòng]`, không dùng link chung, không trích tài liệu của hệ thống khác và **tuyệt đối không lấy câu trả lời của một AI khác làm bằng chứng**.
- **Phản biện có lý do & đúng giá trị biên:** Kết luận rõ `Đúng / Sai / Thiếu bằng chứng` kèm giải thích nguyên nhân kỹ thuật; các test biên kiểm đúng ranh giới (`N-1`, `N`, `N+1`, ví dụ `chunk_overlap == chunk_size` trả `422`).
- **Thực nghiệm chạy thật:** Mọi bài so sánh Prompt (Tệ/Khá/Tốt & Trước/Sau) đều chạy tách biệt trên phiên độc lập và đối chiếu với `python -m pytest -v` (`34/34` pass) cùng HTTP probe thực tế.

---

## Cấu trúc thư mục

```text
.
├── app/
│   ├── api/
│   │   ├── routes.py              # Endpoints: /documents, /file, /upload, /text
│   │   └── schemas.py             # Pydantic schemas cho Request, Response, ChunkMetadata, Error
│   ├── core/
│   │   ├── config.py              # Settings đọc từ biến môi trường / .env (frozen dataclass)
│   │   └── exceptions.py          # Hệ thống Exception nghiệp vụ ánh xạ HTTP status code
│   └── ingestion/
│       ├── loader.py              # BaseDocumentLoader, TextDocumentLoader, DocumentLoaderFactory
│       ├── cleaner.py             # clean_text(): chuẩn hóa Unicode NFC tiếng Việt & khoảng trắng
│       ├── chunker.py             # chunk_text(): chia đoạn theo ranh giới từ kèm overlap & offset
│       └── pipeline.py            # IngestionPipeline điều phối Loader -> Cleaner -> Chunker
├── data/
│   └── mock_documents/            # 5 tài liệu giả lập nghiệp vụ ABC Corporation (.txt)
├── docs/
│   ├── ai_engineer_rules.md       # Quy tắc làm việc AI Engineer tích hợp Tuần 1 & Tuần 2
│   ├── architecture.md            # Tài liệu kiến trúc hệ thống
│   ├── data_classification.md     # Bảng phân loại an toàn dữ liệu AI (dự thảo học tập)
│   ├── data_flow.md               # Luồng xử lý dữ liệu chi tiết
│   ├── module_map.md              # Bản đồ 13 file module & Bảng 8 thuật ngữ cốt lõi
│   ├── week1_ai_verification.md   # Bảng kiểm chứng 5 nhận định AI ở Tuần 1
│   ├── week1_scope.md             # Phạm vi, đầu vào/đầu ra và giới hạn Tuần 1
│   └── week2/
│       ├── Bo_5_Prompt_Mau_Tuan2.md
│       └── So_Do_Luong_Chuc_Nang_Tuan2.md
├── reports/
│   ├── week_01/                   # Báo cáo Word/PDF & 5 ảnh minh chứng Tuần 1
│   └── week_02/                   # Hồ sơ Word (.docx) & 4 ảnh minh chứng Tuần 2
├── tests/
│   ├── test_api.py                # Kiểm thử API FastAPI & trường hợp lỗi HTTP
│   ├── test_chunker.py            # Kiểm thử logic chunking, overlap, vị trí & validation
│   ├── test_cleaner.py            # Kiểm thử chuẩn hóa NFC & khoảng trắng
│   └── test_loader.py             # Kiểm thử đọc UTF-8-SIG, BOM, file rỗng & kiểm tra định dạng
├── main.py                        # Entry point FastAPI & exception handlers toàn cục
├── requirements.txt               # Thư viện phụ thuộc Python
├── .env.example                   # Mẫu biến môi trường (không chứa bí mật)
└── .gitignore
```

---

## Cài đặt & Khởi chạy nhanh (Quickstart)

### 1. Yêu cầu & Cài đặt phụ thuộc
- Python **3.11+**

```powershell
Copy-Item .env.example .env
pip install -r requirements.txt
```

### 2. Khởi chạy FastAPI Server

```powershell
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Tài liệu API tương tác sau khi khởi chạy:
- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Health Check:** `GET http://127.0.0.1:8000/health`

### 3. Danh sách Endpoint

| Method | Endpoint | Chức năng | Mã lỗi nghiệp vụ chính |
|---|---|---|---|
| `GET` | `/health` | Kiểm tra trạng thái hoạt động của dịch vụ | — |
| `GET` | `/api/v1/ingestion/documents` | Liệt kê danh sách file `.txt` trong `DATA_DIR` | `400` |
| `POST` | `/api/v1/ingestion/file` | Nạp và chia đoạn file từ `DATA_DIR` | `400`, `403`, `404`, `415`, `422` |
| `POST` | `/api/v1/ingestion/upload` | Tải file `.txt` (`multipart/form-data`) để xử lý | `400`, `415`, `422` |
| `POST` | `/api/v1/ingestion/text` | Làm sạch và chia đoạn chuỗi văn bản thô gửi trực tiếp | `400`, `422` |

#### Ví dụ gọi API bằng PowerShell (`Invoke-RestMethod`)

```powershell
$body = '{"file_path":"01_quy_trinh_lam_viec.txt","chunk_size":400,"chunk_overlap":80}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/ingestion/file `
  -ContentType "application/json; charset=utf-8" -Body $body
```

---

## Kiểm thử (Testing)

Chạy toàn bộ `34` unit test và API integration test bằng Pytest:

```powershell
python -m pytest -v
```

Bộ kiểm thử bao phủ:
- [`tests/test_loader.py`](tests/test_loader.py): Đọc tệp tiếng Việt UTF-8 / UTF-8-SIG BOM, tệp không tồn tại, tệp rỗng, tệp vượt kích thước, định dạng ngoài `.txt`.
- [`tests/test_cleaner.py`](tests/test_cleaner.py): Chuẩn hóa NFD → NFC, thống nhất CRLF/LF, xử lý khoảng trắng và dòng trống liên tiếp.
- [`tests/test_chunker.py`](tests/test_chunker.py): Chia đoạn văn bản dài/ngắn, chồng lấn (`overlap`), cắt theo ranh giới từ, validate tham số `chunk_size`/`chunk_overlap` và bảo toàn độ chính xác vị trí `start_position`/`end_position`.
- [`tests/test_api.py`](tests/test_api.py): Kiểm thử toàn bộ các endpoint `/health`, `/documents`, `/file`, `/upload`, `/text` cùng kịch bản chặn Path Traversal (`403`) và lỗi định dạng (`415`).

---

## Hồ sơ bàn giao & Tài liệu chuyên môn

### Tuần 2 — Đọc hiểu mã nguồn, kiểm chứng & thiết kế Prompt
- **Hồ sơ tổng hợp đầy đủ (Word duy nhất):** [`reports/week_02/Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_2.docx`](reports/week_02/Ho_So_Thuc_Hanh_Va_Bai_Tap_Tuan_2.docx) (16 trang, có Header/Footer đánh số trang, Bản đồ đọc nhanh, tóm tắt dễ hiểu 4 bước, đầy đủ Bước 1–5, Bắt buộc 1 & 2, Bài mở rộng, 5 câu Tự kiểm tra, Đúc kết chuyên sâu & 4 ảnh minh chứng).
- **Bản Markdown tham khảo:** [Bộ 5 Prompt mẫu](docs/week2/Bo_5_Prompt_Mau_Tuan2.md) · [Sơ đồ luồng chức năng](docs/week2/So_Do_Luong_Chuc_Nang_Tuan2.md)
- **Chỉ mục báo cáo Tuần 2 & Minh chứng:** [`reports/week_02/README.md`](reports/week_02/README.md)
- **Tài liệu nền tảng áp dụng xuyên suốt:** [`docs/ai_engineer_rules.md`](docs/ai_engineer_rules.md) · [`docs/module_map.md`](docs/module_map.md)

### Tuần 1 — Xây dựng Module & Kiểm chứng độ chính xác AI
- **Chỉ mục báo cáo Tuần 1:** [`reports/week_01/README.md`](reports/week_01/README.md)
- **Báo cáo Bắt buộc 1 (Kiểm chứng AI):** [`reports/week_01/Bao_Cao_Thuc_Hanh_Tuan_1_Kiem_Chung_AI.docx`](reports/week_01/Bao_Cao_Thuc_Hanh_Tuan_1_Kiem_Chung_AI.docx) · [PDF](reports/week_01/Bao_Cao_Thuc_Hanh_Tuan_1_Kiem_Chung_AI.pdf)
- **Báo cáo Bắt buộc 2 (Phân loại dữ liệu AI):** [`reports/week_01/Bang_Phan_Loai_Du_Lieu_AI_Tuan_1.docx`](reports/week_01/Bang_Phan_Loai_Du_Lieu_AI_Tuan_1.docx) · [PDF](reports/week_01/Bang_Phan_Loai_Du_Lieu_AI_Tuan_1.pdf)
- **Bài tập Mở rộng (So sánh 2 cách hỏi):** [`reports/week_01/So_Sanh_Hai_Prompt_Tuan_1.docx`](reports/week_01/So_Sanh_Hai_Prompt_Tuan_1.docx) · [PDF](reports/week_01/So_Sanh_Hai_Prompt_Tuan_1.pdf)
- **Phụ lục minh chứng:** [`reports/week_01/Phu_Luc_Minh_Chung_Tuan_1.docx`](reports/week_01/Phu_Luc_Minh_Chung_Tuan_1.docx) · [PDF](reports/week_01/Phu_Luc_Minh_Chung_Tuan_1.pdf)
- **Tài liệu kỹ thuật gốc:** [`docs/architecture.md`](docs/architecture.md) · [`docs/data_flow.md`](docs/data_flow.md) · [`docs/week1_scope.md`](docs/week1_scope.md) · [`docs/week1_ai_verification.md`](docs/week1_ai_verification.md) · [`docs/data_classification.md`](docs/data_classification.md)
