# Trustworthy Enterprise RAG Platform — Week 1: Document Ingestion & Chunking Module

Module đầu tiên trong lộ trình 12 tuần xây dựng nền tảng **Trustworthy Enterprise AI Knowledge Intelligence Platform** (Nền tảng AI tri thức doanh nghiệp có kiểm chứng, bảo mật và đánh giá chất lượng).

> **Lưu ý phạm vi Tuần 1:** Giai đoạn này chỉ tập trung xây dựng và kiểm chứng vững chắc lớp **Document Ingestion & Chunking** (đọc file `.txt` UTF-8, làm sạch văn bản tiếng Việt, chia đoạn có overlap kèm metadata, phục vụ qua FastAPI và kiểm thử bằng Pytest). Các thành phần Embedding, Vector DB, Reranking, LLM Generation, Agent chưa triển khai ở tuần này.

---

## 1. Cấu trúc thư mục dự án

```text
.
├── app/
│   ├── __init__.py
│   ├── api/
│   │   ├── __init__.py
│   │   ├── routes.py          # Các endpoint FastAPI cho ingestion
│   │   └── schemas.py         # Pydantic request/response & error schemas
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py          # Cấu hình đọc từ .env (không hardcode bí mật)
│   │   └── exceptions.py      # Các custom exception theo nghiệp vụ
│   └── ingestion/
│       ├── __init__.py
│       ├── loader.py          # BaseDocumentLoader (mở rộng PDF/DOCX sau), TextDocumentLoader
│       ├── cleaner.py         # Chuẩn hóa Unicode NFC, khoảng trắng, xuống dòng
│       ├── chunker.py         # Chia đoạn với overlap & metadata vị trí chính xác
│       └── pipeline.py        # Điều phối Loader -> Cleaner -> Chunker
├── data/
│   └── mock_documents/        # 5 tài liệu giả lập của ABC Corporation
├── docs/
│   ├── architecture.md
│   ├── data_flow.md
│   ├── week1_scope.md
│   ├── week1_ai_verification.md
│   └── data_classification.md
├── tests/
│   ├── test_loader.py
│   ├── test_cleaner.py
│   ├── test_chunker.py
│   └── test_api.py
├── main.py                    # Entry point khởi chạy FastAPI
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## 2. Yêu cầu môi trường & Cài đặt

- Python `3.11+`
- Tạo file cấu hình cục bộ từ mẫu (không chứa bí mật thật):

```powershell
Copy-Item .env.example .env
pip install -r requirements.txt
```

---

## 3. Cách chạy Backend API

Khởi động FastAPI server bằng `uvicorn`:

```powershell
python -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Sau khi chạy thành công, truy cập tài liệu API tương tác:
- **Swagger UI:** `http://127.0.0.1:8000/docs`
- **ReDoc:** `http://127.0.0.1:8000/redoc`
- **Health check:** `GET http://127.0.0.1:8000/health`

### Các endpoint chính

| Method | Endpoint | Mô tả |
|--------|----------|-------|
| `GET` | `/health` | Kiểm tra trạng thái hoạt động của service |
| `GET` | `/api/v1/ingestion/documents` | Liệt kê các file `.txt` hợp lệ trong `DATA_DIR` |
| `POST` | `/api/v1/ingestion/file` | Đọc, làm sạch và chia đoạn một file trong `DATA_DIR` |
| `POST` | `/api/v1/ingestion/upload` | Tải lên file `.txt` qua `multipart/form-data` để xử lý |
| `POST` | `/api/v1/ingestion/text` | Làm sạch và chia đoạn trực tiếp chuỗi văn bản đầu vào |

### Ví dụ gọi API bằng PowerShell (`Invoke-RestMethod`)

```powershell
$body = '{"file_path":"01_quy_trinh_lam_viec.txt","chunk_size":400,"chunk_overlap":80}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/ingestion/file `
  -ContentType "application/json; charset=utf-8" -Body $body
```

---

## 4. Cách chạy kiểm thử (Pytest)

Chạy toàn bộ bộ kiểm thử đơn vị và kiểm thử API:

```powershell
python -m pytest -v
```

---

## 5. Tài liệu đi kèm

- Kiến trúc hệ thống: [docs/architecture.md](docs/architecture.md)
- Luồng xử lý dữ liệu: [docs/data_flow.md](docs/data_flow.md)
- Phạm vi Tuần 1: [docs/week1_scope.md](docs/week1_scope.md)
- Nhật ký kiểm chứng AI với mã nguồn: [docs/week1_ai_verification.md](docs/week1_ai_verification.md)
- Bảng phân loại an toàn dữ liệu (dự thảo): [docs/data_classification.md](docs/data_classification.md)
