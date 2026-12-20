# Production Runbook

> Trạng thái xác minh: các file dưới đây đã được viết nhưng **chưa chạy thật** vì máy phát triển chưa cài Docker Desktop. Chỉ `pytest` và `alembic upgrade head --sql` (offline) đã được chạy thật.

## 1. Khởi động

```powershell
Copy-Item .env.example .env        # tự đặt POSTGRES_PASSWORD và JWT_SECRET_KEY (>= 32 ký tự)
docker compose up -d postgres      # chỉ database
python -m alembic upgrade head     # tạo schema + HNSW index + RLS
docker compose --profile app up -d --build   # API (tùy chọn)
```

- API: `http://127.0.0.1:8000/docs`
- Liveness: `GET /health` — Readiness (DB + pgvector): `GET /health/ready`

## 2. Bảo mật khi triển khai

| Hạng mục | Cách thực hiện |
|---|---|
| Bí mật | Chỉ nằm trong `.env` (đã nằm trong `.gitignore` và `.dockerignore`) |
| Xác thực | Đặt `AUTH_ENABLED=true` và `JWT_SECRET_KEY` ngẫu nhiên >= 32 ký tự (cấu hình sai sẽ làm ứng dụng không khởi động) |
| Container | Chạy bằng user không phải root (`Dockerfile`) |
| Cổng mạng | Postgres và API chỉ bind `127.0.0.1` |
| Cách ly tenant | Row-Level Security trong migration `0001`, ứng dụng gọi `set_tenant_context()` |

## 3. Backup / Restore

```powershell
./scripts/backup_postgres.ps1
./scripts/restore_postgres.ps1 -BackupFile backups/<file>.dump
```

Thư mục `backups/` không được commit (nên thêm vào `.gitignore`).

## 4. CI

`.github/workflows/ci.yml` chạy `pytest` và kiểm tra migration Alembic ở chế độ offline mỗi lần push/PR.

## 5. Hạn chế đã biết

- Chưa có endpoint ingest ghi vào PostgreSQL và endpoint hỏi đáp end-to-end dùng Ollama (hiện có engine + `POST /api/v1/rag/verify-claims`).
- Embedding mới có adapter, chưa chạy với Ollama thật nên chưa có số đo dense retrieval.
- Chưa có giao diện người dùng và monitoring/metrics.
