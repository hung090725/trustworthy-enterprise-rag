# Environment Variables

Danh mục biến môi trường được đọc tại `app/core/config.py`:

| Biến | Mặc định | Mô tả |
|---|---|---|
| `APP_ENV` | `development` | `development` \| `testing` \| `staging` \| `production` (`staging`/`production` bắt buộc `AUTH_ENABLED=true`) |
| `DATA_DIR` | `data/mock_documents` | Thư mục chứa tài liệu nội bộ cho `/api/v1/ingestion/file` |
| `DEFAULT_CHUNK_SIZE` | `500` | Kích thước chunk mặc định (`> 0`) |
| `DEFAULT_CHUNK_OVERLAP` | `100` | Vùng chồng lấn (`>= 0` và `< DEFAULT_CHUNK_SIZE`) |
| `MAX_FILE_SIZE_BYTES` | `5242880` | Giới hạn upload tối đa (5 MB) |
| `DATABASE_URL` | `""` | Chuỗi kết nối PostgreSQL + pgvector (`postgresql+psycopg://...`) |
| `DB_POOL_SIZE` / `DB_MAX_OVERFLOW` | `5` / `10` | Kích thước connection pool SQLAlchemy |
| `AUTH_ENABLED` | `false` | Bật xác thực JWT bắt buộc trên các endpoint RAG & Admin |
| `JWT_SECRET_KEY` | `""` | Khóa bí mật JWT (`>= 32` ký tự khi `AUTH_ENABLED=true`) |
| `AI_PROVIDER` | `gemini` | `gemini` (mặc định) hoặc `ollama` (local/on-prem) |
| `EMBEDDING_DIMENSION` | `768` | Số chiều vector cố định khớp `VECTOR(768)` |
| `GEMINI_API_KEY` | `""` | API key Google AI Studio (chỉ đặt trong `.env` local) |
| `GEMINI_EMBEDDING_MODEL` / `GEMINI_LLM_MODEL` | `gemini-embedding-001` / `gemini-3.5-flash-lite` | Model Gemini mặc định |
| `OLLAMA_BASE_URL` / `OLLAMA_EMBEDDING_MODEL` / `OLLAMA_LLM_MODEL` | `http://127.0.0.1:11434` / `nomic-embed-text` / `qwen2.5:7b` | Cấu hình Ollama local |
| `ALLOWED_ORIGINS` | `""` | Danh sách origin CORS phân tách dấu phẩy |
