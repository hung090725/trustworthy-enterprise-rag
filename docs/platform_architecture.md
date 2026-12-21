# Kiến trúc Tổng thể — Trustworthy Enterprise AI Knowledge Intelligence Platform (Lượt 1 – Lượt 5)

> Tài liệu này bổ sung kiến trúc cho các module đã triển khai ở Lượt 2–5, giữ nguyên [architecture.md](architecture.md) của Tuần 1–2.

## 1. Sơ đồ luồng End-to-End

```mermaid
flowchart TB
    Client["Client / Swagger UI"] --> MW["FastAPI + Security Headers + X-Request-ID (main.py)"]
    MW --> Auth["JWT / RBAC Guard (app/core/security.py)"]

    Auth --> IngestAPI["Ingestion API (/api/v1/ingestion/*)"]
    IngestAPI --> Pipeline["Loader -> Cleaner (NFC) -> Chunker (app/ingestion/)"]

    Auth --> RagAPI["RAG API (/api/v1/rag/ask, /verify-claims)"]
    RagAPI --> Retriever["Hybrid RRF Retrieval + Tenant/RBAC Filter (app/retrieval/hybrid.py)"]
    Retriever -->|"Không đủ bằng chứng"| Abstain["Abstain: insufficient_evidence (không gọi LLM)"]
    Retriever -->|"Có bằng chứng hợp lệ"| Provider["AI Provider Factory: Gemini Free API 768d (default) / Ollama Local (app/ai/)"]
    Provider --> Verifier["Backend Citation Verifier (app/rag/evidence_first.py)"]
    Verifier -->|"Chỉ giữ claim khớp trích dẫn"| Answer["Verified Answer + Offset Nguồn"]

    subgraph Storage["PostgreSQL + pgvector (Lượt 2 — Docker Compose)"]
        DB[("tenants, users, documents, document_chunks VECTOR(768), document_access_grants, audit_logs + RLS")]
    end

    subgraph QA["Evaluation & CI/CD (Lượt 4–5)"]
        Eval["Golden QA Dataset + Metrics (app/evaluation/metrics.py)"]
        CI["GitHub Actions CI + Dockerfile + Backup/Restore"]
    end
```

## 2. Bản đồ Module hiện có

| Tầng | Đường dẫn | Vai trò chính | Trạng thái kiểm chứng |
|---|---|---|---|
| **Core & Security** | `app/core/config.py`, `exceptions.py`, `security.py` | Cấu hình fail-fast, exception HTTP chuẩn, hash mật khẩu `scrypt`, JWT `PyJWT`, RBAC & chặn chéo tenant | Đã kiểm chứng (`pytest`) |
| **Ingestion** | `app/ingestion/loader.py`, `cleaner.py`, `chunker.py`, `pipeline.py` | Đọc `.txt` UTF-8-SIG, streaming 64KB, làm sạch NFC, chia chunk bảo toàn offset | Đã kiểm chứng (`pytest`) |
| **Database** | `app/db/models.py`, `session.py`, `alembic/versions/0001_initial_pgvector_schema.py` | 6 bảng ORM, `Vector(768)` HNSW cosine index, `pg_trgm`, Row-Level Security (RLS) | Đã kiểm chứng metadata + `alembic upgrade head --sql` (chưa chạy DB thật do chưa cài Docker Desktop) |
| **AI & Retrieval** | `app/ai/gemini_client.py`, `ollama_client.py`, `factory.py`, `app/retrieval/hybrid.py` | Provider trừu tượng chuyển đổi qua `AI_PROVIDER=gemini|ollama` (`.env`), cố định embedding **768 chiều**, retry chống `429`, Hybrid RRF lọc tenant/RBAC trước khi xếp hạng | Đã kiểm chứng (`pytest` + Ollama 768d live) |
| **Evidence-first RAG** | `app/rag/evidence_first.py`, `service.py`, `routes.py`, `schemas.py` | `POST /api/v1/rag/ask` và `POST /api/v1/rag/verify-claims`, đối chiếu quote nguyên văn & offset tài liệu | Đã kiểm chứng (`pytest`, fake LLM) |
| **Evaluation** | `app/evaluation/metrics.py`, `data/eval/abc_corp_golden_qa.json` | Đo `Recall@K`, `MRR`, `Quote Hit Rate`, `Citation Precision`, `Abstention Accuracy` và test hồi quy bảo mật | Đã đo thật baseline lexical trên 10 ca golden |
| **Production** | `Dockerfile`, `docker-compose.yml`, `.github/workflows/ci.yml`, `scripts/*_postgres.ps1`, `docs/production_runbook.md` | Đóng gói non-root, CI tự động, backup/restore | Đã tạo, chờ Docker Desktop để chạy thật |
