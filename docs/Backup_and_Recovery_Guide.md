# Backup & Recovery Guide

## 1. Sao lưu (Backup)
Chạy script backup trước khi nâng cấp schema hoặc định kỳ hằng ngày:
```powershell
.\scripts\backup_postgres.ps1
```
Bản sao lưu dùng định dạng `pg_dump --format=custom`, lưu ngoài Git tại `backups/` (đã chặn bởi `.gitignore` và `.dockerignore`).

## 2. Khôi phục (Restore)
```powershell
.\scripts\restore_postgres.ps1 -BackupFile backups\<ten_file>.dump
python -m alembic current
```
Sau khi restore, kiểm tra `/health/ready` trả `status: "ready"` và `pgvector: true`.

## 3. Khôi phục sự cố (Disaster Recovery)
1. **Lỗi Migration**: Chạy `python -m alembic downgrade -1` hoặc restore bản dump trước migration.
2. **Nghi ngờ lộ Secret**: Xoay vòng `JWT_SECRET_KEY` / `GEMINI_API_KEY` / `DATABASE_URL` trong `.env`, gọi `POST /api/v1/auth/sessions/revoke-all`, kiểm tra `audit_logs`.
3. **Provider AI gián đoạn**: `CircuitBreaker` ngắt nhanh `503`; đổi `AI_PROVIDER=ollama` trong `.env` để chuyển sang mô hình local.
