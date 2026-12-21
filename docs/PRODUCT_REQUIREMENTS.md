# Product Requirements (Verified State)

| Nhóm Yêu cầu | Yêu cầu Cốt lõi | Trạng thái Thực tế |
|---|---|---|
| **Ingestion** | Hỗ trợ `.txt`, `.md`, `.html`, `.csv`, `.pdf`, `.docx`, `.xlsx`; streaming 64KB; quét magic bytes & ZIP bomb; state machine (`queued/running/completed/failed/dead_letter/cancelled`) | `VERIFIED` (OCR cho PDF scan: `NOT IMPLEMENTED`) |
| **Database** | PostgreSQL 16 + `pgvector` (768d), 23 bảng chuẩn hóa, 6 migrations Alembic, connection pooling | `VERIFIED` |
| **Security** | JWT + Refresh rotation, `scrypt`, brute-force lockout, RBAC, `FORCE RLS` (22 bảng), chống Prompt Injection & XSS | `VERIFIED` (`TokenRevocationStore` hiện lưu RAM) |
| **RAG & Citation** | Hybrid RRF, reranker fallback, deduplication, non-silent token truncation, verbatim citation & contradiction detection | `VERIFIED` |
| **Evaluation & UX** | Golden datasets, 29 chỉ số, regression gate, Web Portal tiếng Việt (Chat, Upload, Docs, Jobs, Eval, Admin, Login) | `VERIFIED` |
