# Giai đoạn 13 — DevOps, Deployment & Disaster Recovery

## 1. Phân tách 4 môi trường

| Môi trường | `APP_ENV` | `AUTH_ENABLED` | Mục đích & Cấu hình |
|---|---|---|---|
| **Development** | `development` | `false` / `true` | Chạy local (`start_platform.bat` hoặc `docker compose --profile app up`), dùng dữ liệu giả lập |
| **Testing** | `testing` | `true` / `false` | Chạy CI & `pytest` tự động với SQLite in-memory / mock transports |
| **Staging** | `staging` | **Bắt buộc `true`** | Kiểm thử tích hợp trước production (`_validate_settings` chặn nếu `AUTH_ENABLED=false`) |
| **Production** | `production` | **Bắt buộc `true`** | Không chạy `--reload` hay debug; dùng `.env.production.example` làm mẫu, `JWT_SECRET_KEY >= 32` ký tự |

## 2. Docker, PostgreSQL + pgvector & CI/CD

- **`Dockerfile`**: Multi-stage build, chạy bằng user không đặc quyền `USER app`, `APP_ENV=production`, có `HEALTHCHECK`, không copy `.env` hay `tests/` (đã chặn bởi `.dockerignore`).
- **`docker-compose.yml`**: Dịch vụ `postgres` (`pgvector/pgvector:pg16` + persistent volume `postgres_data` + `pg_isready`), dịch vụ `migrate` chạy `alembic upgrade head`, và dịch vụ `api` có `healthcheck` phụ thuộc `migrate` thành công.
- **CI/CD (`.github/workflows/ci.yml`)**: Tự động chạy `pytest -v`, `alembic upgrade head --sql`, `verify_production_readiness.py`, kiểm tra dependency (`pip check`, `pip-audit`) và quét container image (`aquasecurity/trivy-action` cho `CRITICAL,HIGH`).

## 3. Backup, Restore & Khôi phục sau sự cố (Disaster Recovery)

1. **Backup**: Chạy `scripts/backup_postgres.ps1` (hoặc `pg_dump --format=custom`) trước mỗi đợt migration lớn; lưu tại thư mục `backups/` ngoài Git.
2. **Restore**: Chạy `scripts/restore_postgres.ps1` để phục hồi bản dump, sau đó chạy `python -m alembic current` và `/health/ready` để xác minh.
3. **Khôi phục sự cố (Incident Recovery)**:
   - *Lỗi migration*: Chạy `python -m alembic downgrade -1` hoặc restore bản backup trước migration.
   - *Lộ secret*: Xoay vòng `JWT_SECRET_KEY` / `GEMINI_API_KEY` / `DATABASE_URL`, thu hồi session qua `POST /api/v1/auth/sessions/revoke-all`, kiểm tra `audit_logs`.
   - *Gián đoạn AI provider*: `CircuitBreaker` tự động ngắt nhanh `503` (tránh treo worker); có thể chuyển `AI_PROVIDER=ollama` trong `.env` để chạy offline dự phòng.
