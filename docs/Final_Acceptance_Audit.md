# Final Acceptance Audit

## 1. Xác nhận trạng thái các hạng mục cốt lõi
- **Security Hardening (P0)**: Đã khóa xác thực & RBAC trên toàn bộ endpoints Ingestion, chặn cross-tenant & tự tạo tenant, bật `FORCE ROW LEVEL SECURITY` trên 22 bảng, áp dụng role `rag_app_user` (`NOBYPASSRLS`), và cấu hình CI chặn CVE (`pip-audit` + Trivy `exit-code: "1"`).
- **Database Integrity (P0)**: 6 migrations (`0001` → `0006`) đã chạy thật trên Neon PostgreSQL + `pgvector` 768d + `GIN` FTS.
- **AI, RAG & Evaluation (P1)**: Đã kiểm chứng Hybrid RRF, Evidence-first Citation Verification, chống Prompt Injection, Abstention, 29 chỉ số đánh giá và phân tích Failure Cases.
- **Observability & UX (P1/P2)**: Circuit Breaker, Correlation ID, PII/JWT-safe JSON logging, `/metrics`, và Web Portal 15 màn hình kèm lịch sử hội thoại phiên.

## 2. Giới hạn môi trường kiểm thử cục bộ (Ghi nhận trung thực)
- Trên máy phát triển Windows hiện tại chưa cài Docker Desktop và PostgreSQL client (`pg_dump`), do đó `docker build`, `docker compose up`, `backup_postgres.ps1`/`restore_postgres.ps1`, và `ollama` local inference chưa được chạy trực tiếp tại máy trạm; các bước build/scan container được cấu hình chạy tự động trên GitHub Actions CI.
- Toàn bộ các giới hạn kiến trúc còn lại được công khai tại [`docs/Known_Limitations.md`](Known_Limitations.md).
