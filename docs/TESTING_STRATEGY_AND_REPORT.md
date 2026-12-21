# Comprehensive Testing Strategy & Report (Phase 9)

## 1. Chiến lược Kiểm thử 7 Tầng
1. **Unit Tests:** Kiểm tra từng module (`chunker`, `cleaner`, `loader`, `state_machine`, `evidence_first`, `hybrid`, `reranker`, `metrics`, `security`, `vector_utils`).
2. **Integration Tests:** Kiểm tra API FastAPI, SQLAlchemy + SQLite/PostgreSQL, `pgvector` SQL pushdown, Auth JWT/Refresh/Lockout, Ingestion, Evaluation.
3. **End-to-End (E2E) Tests:** Kiểm tra luồng hoàn chỉnh từ upload/ingest → hybrid retrieval → Evidence-first LLM → citation verification → audit/history (`test_phase10_e2e_edge_property_load.py` và live E2E trên Neon + Gemini).
4. **Security Tests:** Anonymous access (`401`), unauthorized/RBAC (`403`), privilege escalation, IDOR, cross-tenant leakage, live PostgreSQL `FORCE ROW LEVEL SECURITY` (`scripts/verify_rls_isolation.py`), prompt injection, malicious uploads (ZIP bomb, path traversal, magic bytes), output secret redaction.
5. **Edge Case & Property-Based Tests:** Chuỗi rỗng/null/whitespace, Unicode NFC/NFD tiếng Việt, câu hỏi dài, file hỏng/vượt dung lượng, duplicate job/document, partial transaction rollback, reranker failure fallback, provider/DB timeout, malformed/truncated LLM JSON.
6. **Load Tests:** Concurrent upload, concurrent search, concurrent API health (`scripts/run_load_test.py`).
7. **Regression Tests:** Mọi lỗi đã phát hiện đều có test hồi quy (`test_database_engineering.py`, `test_phase4_advanced_rag.py`, `test_phase5_6_7_engineering.py`, `test_phase8_frontend_ux.py`).

## 2. Tổng hợp Kết quả Thực thi Thực tế
- **Môi trường:** Windows 11 · Python `3.11.9` · `pytest 9.2.0` · Neon PostgreSQL 16 + `pgvector` · Gemini Free API.
- **Lưu ý trung thực:** Không dùng `coverage` để suy diễn độ đúng nghiệp vụ; chỉ báo cáo kết quả thực tế từ lệnh đã chạy.
- **Tóm tắt:**
  - `python -m pytest -q`: **193 passed** (0 failed, 0 skipped).
  - `python scripts/verify_rls_isolation.py`: `FORCE_RLS_TABLES=22`, `OTHER_TENANT=0` (`PASSED`).
  - `python scripts/verify_production_readiness.py`: `PRODUCTION READINESS: ALL CHECKS PASSED`.
  - **Local `BLOCKED`:** Docker build & `pg_dump`/`pg_restore` CLI chưa chạy trên máy Windows không cài Docker Desktop/PG client.
