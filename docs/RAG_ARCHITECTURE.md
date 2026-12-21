# RAG Architecture (Phase 4)

## 1. End-to-End Pipeline
```mermaid
flowchart LR
    Q["Question"] --> V["Pydantic Validation"]
    V --> A["Auth & RBAC (resolve_request_user)"]
    A --> E["Query Embedding (768d + Circuit Breaker)"]
    E --> R["Hybrid Retrieval (pgvector HNSW + PostgreSQL FTS + RRF)"]
    R --> P["Pre-LLM Permission & Tenant Filter"]
    P --> RR["LexicalPhraseReranker (with RRF Fallback)"]
    RR --> C["Context Assembly (Dedup + Token Budget + Untrusted Tags)"]
    C --> L["Evidence-First LLM (JSON Atomic Claims)"]
    L --> CV["Backend Citation & Quote Verification + Contradiction Check"]
    CV --> RESP["Response (verified / partially_verified / insufficient_evidence)"]
```

## 2. Nguyên tắc Thiết kế Cốt lõi
- **Bảo mật trước ngữ cảnh (Pre-LLM Filtering):** Lọc `tenant_id`, `deleted_at IS NULL`, `classification`, `department` tại database/repository trước khi dữ liệu chạm tới LLM.
- **Evidence-First:** LLM chỉ xuất JSON gồm các claim nguyên tử gắn `evidence_id` và `quote` nguyên văn; backend kiểm chứng lại toàn bộ trước khi trả lời.
- **Không lược bỏ âm thầm:** `select_evidence_within_budget()` loại trùng lặp và trả về `omitted_evidence_count` để cảnh báo minh bạch nếu ngữ cảnh vượt ngân sách token.
