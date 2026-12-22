# Production Runbook & DR Drill Log

## 1. Xử lý Sự cố Vận hành 24/7 (Incident Playbook)

| Sự cố | Triệu chứng | Hành động Khắc phục Chuẩn |
| :--- | :--- | :--- |
| **PgBouncer Pool Exhausted / Lỗi RLS** | Tăng độ trễ DB hoặc cảnh báo `pool_timeout` | Kiểm tra `POOL_MODE=transaction`, xác nhận mọi session qua `get_db()` dùng `set_config(..., true)`, tăng `default_pool_size` trên `deploy/helm/trustworthy-rag/values.yaml`. |
| **Celery Worker OOM / Tắc `q_dlq`** | Job chuyển vào `q_dlq` sau 5 lần retry | Kiểm tra log worker (`worker_max_memory_per_child=512MB`), khắc phục tệp lỗi hoặc endpoint OCR, sau đó chạy `replay_dead_letter(dlq_id)` trong `app/tasks/ingestion.py`. |
| **FPT Token Factory HTTP 429 / Timeout** | Tăng tỷ lệ fallback hoặc chạm trần token | Router tự động kích hoạt `FallbackResilientLLM` sang Local Ollama hoặc hạ bậc model qua `AdaptiveFinOpsGuard`; kiểm tra `ProjectFinOpsChargebackLedger` cho mã dự án. |
| **MCP Rug Pull / Tool Poisoning Alert** | Tool bị khóa tức thì & phát `McpSiemAlert` | Kiểm tra `correlation_id` trên `/api/v1/mcp/security/siem-alerts`, đối chiếu SHA-256 descriptor trước khi phê duyệt lại hoặc thu hồi server khỏi registry. |

---

## 2. Hướng dẫn Triển khai Air-Gapped ODC
Chi tiết danh sách container images đồng bộ Harbor, trọng số mô hình OSPO sạch và bộ đệm `tiktoken` ngoại tuyến xem tại:
- [../../deploy/airgapped/AIRGAPPED_ODC_BUNDLE.md](../../deploy/airgapped/AIRGAPPED_ODC_BUNDLE.md)

---

## 3. Nhật ký Diễn tập Sao lưu & Phục hồi PITR (DR Drill Log)
- **Cấu hình chuẩn**: `docker/pgbackrest/pgbackrest.conf` (mã hóa AES-256-CBC, nén Zstd, đẩy WAL liên tục lên S3/MinIO, mục tiêu **RPO < 1 phút**, **RTO < 15 phút**).
- **Lệnh diễn tập hằng tuần**:
  ```bash
  bash scripts/pitr_backup_and_verify.sh verify-drill
  ```
- **Trạng thái kiểm chứng hiện tại**: Script diễn tập + `pg_verifybackup` và `pitr_backup_and_verify.sh` đã kiểm chứng tự động trong `tests/test_db_hyper_scale_migrations.py` (`PASS`). *(Thực thi `pgbackrest` trực tiếp trên PostgreSQL container thực hiện tại môi trường Linux/Kubernetes staging).*
