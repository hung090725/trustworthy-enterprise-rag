# Deployment Guide

## 1. Phân tách 4 môi trường
- `development`: Cho phép `AUTH_ENABLED=false` để demo local (`start_platform.bat`); `/health/ready` trả `200 demo_ready` nếu chưa cấu hình DB.
- `testing`: Chạy trên GitHub Actions / Pytest với SQLite in-memory và mock transports.
- `staging` & `production`: `app/core/config.py` bắt buộc `AUTH_ENABLED=true` và `JWT_SECRET_KEY >= 32` ký tự; `/health/ready` trả **`503 not_ready`** nếu DB hoặc `pgvector` chưa sẵn sàng; không chạy `--reload`. Mẫu tham khảo: `.env.production.example`.

## 2. Đã xác minh thực tế vs Cấu hình sẵn sàng triển khai
- **Đã chạy & xác minh thực tế**: Kết nối cloud **Neon PostgreSQL 16 + `pgvector`**, chạy đủ 6 Alembic migrations (`0001`→`0006`), kiểm tra `/health/ready` (`200 ready`), `verify_rls_isolation.py` (`PASSED`), và Live E2E với **Gemini API**.
- **Cấu hình sẵn sàng cho Docker / CI (chưa chạy Docker build tại máy trạm Windows)**:
```powershell
Copy-Item .env.example .env
docker compose --profile app up --build -d
```
Thứ tự khởi động trong `docker-compose.yml`: `postgres` (`pgvector:pg16`, healthy) → `migrate` (`alembic upgrade head`) → `api` (`USER app`, healthcheck `/health`).

## 3. CI/CD Security Gates (`.github/workflows/ci.yml`)
Mỗi commit/PR lên `main` chạy: `pytest -v` → `alembic upgrade head --sql` → `verify_production_readiness.py` → `pip check` & `pip-audit` (fail khi có CVE) → `docker build` & `trivy-action` (`exit-code: "1"` cho `CRITICAL,HIGH`, ngoại lệ quản lý qua `.trivyignore`).
