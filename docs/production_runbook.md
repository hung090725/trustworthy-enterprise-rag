# Production & Lightweight Cloud Runbook

## 1. Hai chế độ triển khai (On-Premise Docker & Lightweight Cloud)

Hệ thống thiết kế tách hoàn toàn cấu hình qua `.env` nên chạy y hệt nhau trên cả **Cloud PostgreSQL (Neon)** lẫn **On-Premise Docker (`pgvector/pgvector:pg16`)** mà không đổi một dòng code hay migration nào:

### Phương án A — Siêu nhẹ trên máy cá nhân (Neon Postgres + Gemini Free API — 0 GB ổ cứng)
1. Sao chép tệp mẫu cấu hình:
   ```powershell
   Copy-Item .env.example .env
   ```
2. Mở `.env` (đã bị chặn tuyệt đối trong `.gitignore`) và điền:
   - `DATABASE_URL=postgresql+psycopg://<user>:<pass>@<endpoint>.neon.tech/neondb?sslmode=require` *(chỉ nạp dữ liệu giả lập `ABC Corporation`)*
   - `AI_PROVIDER=gemini`
   - `GEMINI_API_KEY=<key_tu_google_ai_studio>`
3. Chạy migration tạo bảng, chỉ mục HNSW `VECTOR(768)` và Row-Level Security (RLS):
   ```powershell
   python -m alembic upgrade head
   python -m uvicorn main:app --host 127.0.0.1 --port 8000
   ```

### Phương án B — On-Premise / Self-Hosted (Docker Compose + Ollama Local)
File `docker-compose.yml` chuẩn `pgvector/pgvector:pg16` vẫn được giữ sẵn trong repository:
```powershell
docker compose up -d postgres
python -m alembic upgrade head
# Đổi AI_PROVIDER=ollama trong .env nếu muốn chạy hoàn toàn offline không qua mạng ngoài
```

## 2. Chốt an toàn bảo mật & Kiến trúc

| Hạng mục | Thiết kế đã áp dụng |
|---|---|
| **Khóa chặt `.env`** | `.gitignore` và `.dockerignore` chặn `.env` & `.env.*`; `.env.example` chỉ chứa biến rỗng |
| **Không lộ API Key** | `GeminiClient` ẩn key khỏi `__repr__` và thông báo ngoại lệ (`GeminiClientError`) |
| **Cố định Vector `768` chiều** | `EmbedContentConfig(output_dimensionality=768)` đồng nhất 100% với `nomic-embed-text` (Ollama) và cột `VECTOR(768)` trong migration `0001` |
| **Chống lỗi Rate Limit `429`** | Tự động exponential backoff + jitter khi gặp HTTP `429` / `5xx` tạm thời (`GEMINI_MAX_RETRIES=3`) |
| **Không lưu dữ liệu lên server AI** | `interactions.create(..., store=False)` tắt lưu trữ lịch sử prompt mặc định |
| **Cách ly đa Tenant** | Row-Level Security (RLS) cấp PostgreSQL + lọc RBAC trước khi xếp hạng RRF |

## 3. Kiểm tra sức khỏe & CI
- Liveness: `GET /health` — Readiness (kiểm tra kết nối PostgreSQL + extension `vector`): `GET /health/ready`
- CI tự động: `.github/workflows/ci.yml` chạy toàn bộ `pytest` và `alembic upgrade head --sql` mỗi khi push/PR.
