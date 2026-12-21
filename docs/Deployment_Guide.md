# Deployment Guide

## 1. Phân tách 4 môi trường
- `development`: Cho phép `AUTH_ENABLED=false` để demo/phát triển local (`start_platform.bat`).
- `testing`: Chạy tự động trên GitHub Actions / Pytest.
- `staging` & `production`: `app/core/config.py` bắt buộc `AUTH_ENABLED=true` và `JWT_SECRET_KEY >= 32` ký tự; không chạy `--reload`. Mẫu tham khảo: `.env.production.example`.

## 2. Triển khai bằng Docker Compose
```powershell
Copy-Item .env.example .env
# Điền POSTGRES_PASSWORD, JWT_SECRET_KEY (>=32 chars), GEMINI_API_KEY trong .env
docker compose --profile app up --build -d
```
Thứ tự khởi động tự động: `postgres` (`pgvector:pg16`, healthy) → `migrate` (`alembic upgrade head`) → `api` (`uvicorn main:app --host 0.0.0.0 --port 8000` với `USER app`).

## 3. CI/CD Pipeline (`.github/workflows/ci.yml`)
Mỗi commit/PR lên `main` chạy: `pytest -v` → `alembic upgrade head --sql` → `verify_production_readiness.py` → `pip check` & `pip-audit` → `docker build` & `trivy-action` (`CRITICAL,HIGH`).
