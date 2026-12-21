# Release Notes — v0.2.0

## Các thay đổi đã kiểm chứng
- **Security & Multi-Tenancy:** Khóa auth cho toàn bộ ingestion endpoints, `/eval/*`, `/verify-claims`; cô lập tạo tenant vào `POST /api/v1/admin/organizations` (`super_admin`); bật `FORCE ROW LEVEL SECURITY` trên 22 bảng và role `rag_app_user` (`NOBYPASSRLS`); chống DOM XSS và gửi `authHeaders()` ở Web Portal.
- **Database & Ingestion:** Hoàn thiện 6 Alembic migrations (`0001` → `0006`), `pgvector` 768d HNSW + GIN FTS (`1.309ms` live query plan), hỗ trợ 7 định dạng tài liệu, và thêm `IngestionJobManager` state machine (`queued/running/completed/failed/dead_letter/cancelled`).
- **RAG, Evaluation & Cost:** Bổ sung `deduplicate_evidence_candidates()`, `select_evidence_within_budget()` (`omitted_evidence_count`), reranker fallback về RRF, strict Pydantic schema cho `parse_claim_drafts()`, metadata phiên bản trong `FullEvaluationReport`, và `app/ai/cost_accounting.py` + `cost_and_tokens` trên `/metrics`.
