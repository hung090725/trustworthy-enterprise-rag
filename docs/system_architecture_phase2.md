# GIAI ĐOẠN 2 – KIẾN TRÚC HỆ THỐNG (MODULAR MONOLITH)

> **Dự án:** Trustworthy Enterprise AI Knowledge Intelligence Platform  
> **Kiến trúc lựa chọn:** **Modular Monolith** (một ứng dụng FastAPI chia tầng nghiệp vụ rõ ràng + một cụm PostgreSQL/pgvector duy nhất), **không tách microservices máy móc** để phù hợp quy mô vận hành, dễ kiểm thử nguyên khối, đảm bảo transaction ACID và tối ưu chi phí triển khai.

---

## 1. Sơ đồ Thành phần & Luồng Dữ liệu (Component Call Graph)

```mermaid
flowchart TB
    Client["Web UI (app/static/index.html) / Swagger / Client"] --> MW["1. API Gateway & Security Middleware (main.py)\nX-Request-ID, Security Headers, Metrics Timer"]
    MW --> Auth["2. Authentication & Authorization (app/core/security.py)\nJWT PyJWT + scrypt + RBAC/ABAC"]
    Auth --> Tenant["3. Organization & Tenant Management (tenants, users)"]

    Auth -->|"Luồng Ingestion"| IngestAPI["4. Document Ingestion API (app/api/routes.py)\nStreaming 64KB, MIME/Extension, Size Guard"]
    IngestAPI --> Parser["5. Document Parsing (app/ingestion/loader.py)\nText / Pdf / DocxDocumentLoader"]
    Parser --> Cleaner["6. Text Cleaning (app/ingestion/cleaner.py)\nUnicode NFC, LF, Whitespace"]
    Cleaner --> Chunker["7. Document Chunking (app/ingestion/chunker.py)\nWord-boundary + Offset + Overlap"]
    Chunker --> Meta["8. Metadata Management (schemas.py, models.py)\nsource_file, chunk_index, start/end_position, sha256"]
    Meta --> Embed["9. Embedding Generation (app/ai/factory.py)\nGemini 768d (retry 429) / Ollama"]
    Embed --> DocMgr["10. Document Management & Audit (app/db/repository.py)\nIdempotent Save + Grants + AuditLog (ACID Transaction)"]
    DocMgr --> PG[("11. PostgreSQL + pgvector\nHNSW Cosine + pg_trgm + Row-Level Security")]

    Auth -->|"Luồng RAG Hỏi Đáp"| RagAPI["12. RAG API (app/rag/routes.py, service.py)"]
    RagAPI --> PreFilter["Security Gate: Tenant + RBAC Pre-Filter\n(fetch_authorized_candidates + RLS)"]
    PreFilter --> Hybrid["13. Hybrid Retrieval (app/retrieval/hybrid.py)\nVector Cosine + Full-text/Lexical -> RRF"]
    Hybrid --> Rerank["14. Reranking (app/retrieval/reranker.py)\nLexicalPhraseReranker"]
    Rerank -->|"0 bằng chứng đạt ngưỡng"| Abstain["Safe Abstention: insufficient_evidence\n(Không gọi LLM)"]
    Rerank -->|"Có bằng chứng"| Ctx["15. Context Construction (evidence_first.py)\n[EVIDENCE_ID | SOURCE | CHUNK]"]
    Ctx --> LLM["16. LLM Answer Generation (Gemini / Ollama)\nJSON Claims Mode (store=False)"]
    LLM --> Verify["17. Citation & Evidence Verification\nKhớp Quote nguyên văn + Offset cấp tài liệu"]
    Verify --> Obs["18. Audit Logging & Monitoring\naudit_logs + GET /metrics + /health/ready"]

    Eval["19. Quality Evaluation (app/evaluation/metrics.py)\nGolden QA, Recall@K, MRR, QuoteHit, Security Regression"] -.-> Hybrid
    Eval -.-> Verify
```

---

## 2. Bản đồ 20 Thành phần Hệ thống theo Tầng Trách nhiệm

| STT | Thành phần (Theo đặc tả GĐ 2) | Tầng | File / Class thực tế | Trạng thái |
|---|---|---|---|---|
| 1 | **API Gateway / FastAPI** | Presentation | `main.py`, `app/api/routes.py`, `app/rag/routes.py` | `DONE` |
| 2 | **Authentication & Authorization** | Security | `app/core/security.py` (`scrypt`, `PyJWT`, `require_auth`, `require_roles`, `can_access_document`) | `DONE` |
| 3 | **Organization & Tenant Management** | Domain / DB | `app/db/models.py` (`Tenant`, `User`), `set_tenant_context()` | `DONE` (CRUD quản trị tạo qua API/script ở giai đoạn sau) |
| 4 | **Document Management** | Domain / DB | `app/db/models.py` (`Document`, `DocumentAccessGrant`), `DocumentRepository` | `DONE` |
| 5 | **Document Ingestion** | Ingestion | `app/ingestion/pipeline.py` (`IngestionPipeline`), `POST /api/v1/ingestion/*` | `DONE` |
| 6 | **Document Parsing** | Ingestion | `app/ingestion/loader.py` (`TextDocumentLoader`, `PdfDocumentLoader`, `DocxDocumentLoader`) | `DONE` |
| 7 | **Text Cleaning** | Ingestion | `app/ingestion/cleaner.py` (`clean_text()` Unicode NFC) | `DONE` |
| 8 | **Document Chunking** | Ingestion | `app/ingestion/chunker.py` (`chunk_text()`, `validate_chunk_config()`) | `DONE` |
| 9 | **Metadata Management** | Ingestion / DB | `ChunkMetadataSchema`, `DocumentChunk.start_position/end_position/metadata_json` | `DONE` |
| 10 | **Embedding Generation** | AI Provider | `app/ai/gemini_client.py` (`768d` + backoff), `ollama_client.py`, `factory.py` | `DONE` |
| 11 | **PostgreSQL + pgvector** | Storage | `app/db/models.py` (`Vector(768)`), `alembic/versions/0001_*` (HNSW + RLS) | `DONE` (đã migrate & chạy thật trên Neon) |
| 12 | **Full-text Search** | Retrieval | `pg_trgm` extension + `similarity()` trong `build_pgvector_hybrid_sql()` & `lexical_overlap_score()` | `DONE` |
| 13 | **Hybrid Retrieval** | Retrieval | `app/retrieval/hybrid.py` (`retrieve_authorized_hybrid()`, RRF `k=60`) | `DONE` |
| 14 | **Reranking** | Retrieval | `app/retrieval/reranker.py` (`LexicalPhraseReranker`) | `DONE` (bản deterministic nhẹ, có thể cắm cross-encoder sau) |
| 15 | **Context Construction** | RAG | `app/rag/evidence_first.py` (`build_evidence_first_prompt()`) | `DONE` |
| 16 | **LLM Answer Generation** | AI Provider | `GeminiClient.generate()` (`gemini-3.5-flash-lite`, `store=False`) / `OllamaClient` | `DONE` |
| 17 | **Citation & Evidence Verification** | RAG | `app/rag/evidence_first.py` (`verify_claims_against_evidence()`, `_find_quote_span()`) | `DONE` |
| 18 | **Quality Evaluation** | QA / Eval | `app/evaluation/metrics.py`, `data/eval/abc_corp_golden_qa.json`, `tests/test_evaluation_*` | `DONE` |
| 19 | **Audit Logging** | Security / DB | `AuditLog` ORM model, `DocumentRepository.record_audit_event()` | `DONE` |
| 20 | **Monitoring & Observability** | Ops | `app/core/metrics.py` (`MetricsCollector`), `GET /metrics`, `GET /health/ready`, `X-Request-ID` | `DONE` (in-process; đẩy Prometheus/OpenTelemetry khi scale multi-worker) |

---

## 3. Các Quyết định Thiết kế Cốt lõi

### 3.1. Điểm kiểm tra bảo mật (Defense-in-Depth)
1. **Tầng HTTP (`main.py`):** Lọc `X-Request-ID` theo regex, gắn `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, bắt toàn bộ `Exception` chưa xử lý trả `500` ẩn chi tiết nội bộ.
2. **Tầng Xác thực & Phân quyền (`security.py`, `rag/service.py`):** Khi `AUTH_ENABLED=true`, bắt buộc JWT hợp lệ (`401`) và bỏ qua mọi header demo; kiểm tra vai trò bằng `require_roles()` (`403`).
3. **Tầng Ingestion (`routes.py`, `loader.py`):** Chặn Path Traversal (`../`, `\x00`, `candidate == base_dir`) ở cả API lẫn `load_document(allowed_dir=...)`; đọc upload streaming theo chunk `64 KB` và dừng sớm bằng HTTP `413`.
4. **Tầng Retrieval & Database (`hybrid.py`, `repository.py`, Migration `0001`):** Lọc `tenant_id` + `can_access_document()` **trước** khi tính điểm/xếp hạng RRF; bật `Row-Level Security (RLS)` trong PostgreSQL (`set_tenant_context()`).
5. **Tầng Generation & Verification (`evidence_first.py`):** Tắt lưu trữ phía server AI (`store=False`), ép định dạng JSON claims và **backend tự kiểm chứng lại từng câu trích dẫn** trước khi trả cho người dùng.

### 3.2. Dữ liệu được lưu ở đâu?
- **PostgreSQL + pgvector (Neon / Docker):** Dữ liệu nghiệp vụ (`tenants`, `users`, `documents`, `document_access_grants`, `audit_logs`) và tri thức vector (`document_chunks.embedding VECTOR(768)` + `content` + `start_position/end_position`).
- **Tệp cục bộ (`data/mock_documents/`):** Tài liệu giả lập `ABC Corporation` và bộ `data/eval/abc_corp_golden_qa.json`.
- **Biến môi trường (`.env`):** Chỉ lưu bí mật (`DATABASE_URL`, `GEMINI_API_KEY`, `JWT_SECRET_KEY`), bị chặn tuyệt đối trong `.gitignore` và `.dockerignore`.

### 3.3. Khi xảy ra lỗi, hệ thống phản ứng thế nào?
- **Lỗi đầu vào / định dạng / phân quyền:** Trả JSON chuẩn `ErrorResponse(error_code, message, detail)` với mã HTTP chính xác (`400`, `401`, `403`, `404`, `413`, `415`, `422`).
- **Lỗi provider AI tạm thời (`429` Rate Limit / `5xx` / timeout):** `GeminiClient` tự retry theo **exponential backoff + jitter** (`GEMINI_MAX_RETRIES=3`); nếu vẫn lỗi trả `503 LLM_UNAVAILABLE` (ẩn key/chi tiết nhạy cảm).
- **LLM trả JSON sai cấu trúc:** Trả `502 LLM_OUTPUT_INVALID`.
- **Thiếu bằng chứng hoặc LLM bịa trích dẫn:** Tuyệt đối **không trả lời suy diễn** — từ chối an toàn với `status="insufficient_evidence"` hoặc loại bỏ từng claim không khớp nguyên văn (`rejected_claims`).

### 3.4. Bất đồng bộ (Async) vs Đồng bộ (Sync) & Transaction Boundaries
- **Chạy bất đồng bộ (`async def`):**
  - `upload_and_ingest_document` (`POST /api/v1/ingestion/upload`) dùng `await file.read(65536)` để đọc luồng multipart không chặn event loop khi nhận file.
  - Các tác vụ batch nặng về sau (nhúng hàng loạt hàng trăm PDF lớn, chạy benchmark RAGAS dài) được tách khỏi request chính sang background worker nếu vượt quá SLA HTTP.
- **Chạy đồng bộ theo Request (Sync):**
  - Truy vấn SQLAlchemy (`SessionLocal`) + `embed_content` + `interactions.create` + `verify_claims_against_evidence` chạy đồng bộ trong threadpool chuẩn của FastAPI (`def` endpoint), đơn giản và dễ truy vết theo `request_id`.
- **Ranh giới Transaction (ACID):**
  - `DocumentRepository.save_ingested_document()` gom toàn bộ thao tác: `set_tenant_context()` (RLS) $\rightarrow$ ghi `Document` $\rightarrow$ ghi toàn bộ `DocumentChunk` (kèm embedding) $\rightarrow$ ghi `DocumentAccessGrant` $\rightarrow$ ghi `AuditLog` vào **1 transaction duy nhất** (`session.commit()` / `session.rollback()` khi lỗi). Không bao giờ để xảy ra trạng thái "đã lưu Document nhưng mất Chunk hoặc thiếu AuditLog".
