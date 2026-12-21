# Database Recovery & Backup Guide (Phase 2)

## 1. Trạng thái Kiểm chứng Thực tế
- **Alembic Upgrade & Downgrade SQL (`--sql`):** `VERIFIED` (`0001` -> `0006` và `head:base` sinh SQL hợp lệ).
- **Neon PostgreSQL Live Schema & RLS:** `VERIFIED` (`alembic_version = 0006_rag_app_user_nobypassrls`, 22 bảng `FORCE RLS`).
- **Local `pg_dump` / `pg_restore` CLI Execution:** `BLOCKED` trên máy phát triển Windows do chưa cài PostgreSQL client (`pg_dump`) và Docker Desktop.

## 2. Quy trình Backup (Production / Staging)
```bash
# Backup toàn bộ schema + data ở định dạng custom nén
pg_dump "$DATABASE_URL" --format=custom --no-owner --no-privileges --file="backup_$(date +%Y%m%d_%H%M%S).dump"
```
- **Khuyến nghị bảo mật:** Mã hóa file `.dump` trước khi lưu trữ dài hạn (ví dụ AES-256 / KMS), không commit file backup vào Git.
- Với **Neon Postgres**, tận dụng Point-in-Time Recovery (PITR) / Branching trước khi chạy migration lớn.

## 3. Quy trình Restore & Migration Rollback
```bash
# 1. Restore vào database sạch (đã bật extension vector)
psql "$RESTORE_DATABASE_URL" -c "CREATE EXTENSION IF NOT EXISTS vector;"
pg_restore --dbname="$RESTORE_DATABASE_URL" --no-owner --no-privileges --clean --if-exists backup_file.dump

# 2. Hoặc rollback 1 bước migration có kiểm soát
python -m alembic downgrade -1
```

## 4. Kiểm tra Sau Khôi phục
1. Kiểm tra `python -m alembic current` khớp revision kỳ vọng.
2. Chạy `python scripts/verify_rls_isolation.py` để xác nhận 22 bảng vẫn bật `FORCE ROW LEVEL SECURITY` và `rag_app_user` cô lập tenant.
3. Gọi `GET /health/ready` xác nhận trạng thái `ready`.
