# Architecture Decision Records (ADR)

## ADR-001: Chọn Modular Monolith thay vì Microservices
- **Quyết định**: Tổ chức toàn bộ `api`, `ingestion`, `ai`, `retrieval`, `rag`, `evaluation`, `db` trong một Modular Monolith FastAPI.
- **Lý do**: Phù hợp quy mô vận hành hiện tại, giảm độ trễ IPC, giữ transaction ACID dễ dàng khi lưu `Document` + `DocumentChunk` + `ChunkEmbedding` + `AuditLog`, và vẫn giữ ranh giới module rõ ràng để tách worker sau này.

## ADR-002: PostgreSQL 16 + pgvector thay vì Vector DB rời
- **Quyết định**: Dùng chung PostgreSQL cho dữ liệu nghiệp vụ, RBAC, Audit Logs, Full-Text Search (`GIN`) và Vector Search (`HNSW`).
- **Lý do**: Đảm bảo nhất quán giao dịch (không lệch vector với metadata quyền), thực thi **Row Level Security (RLS)** tại tầng database, và tối ưu chi phí vận hành.

## ADR-003: Swappable AI Providers (Gemini 768d + Ollama)
- **Quyết định**: Chuẩn hóa `EmbeddingProvider` & `LLMProvider` protocols, cố định `EMBEDDING_DIMENSION=768` cho cả `gemini-embedding-001` và `nomic-embed-text`.
- **Lý do**: Có thể chạy nhẹ nhàng trên cloud Free Tier (`store=False`) hoặc chuyển về 100% on-premise Ollama chỉ bằng biến `AI_PROVIDER` trong `.env` mà không phải migrate lại chiều vector DB.

## ADR-004: Evidence-first Answering thay vì Generate-then-Cite
- **Quyết định**: Bắt buộc LLM sinh atomic claims kèm `evidence_id` và `quote` nguyên văn, sau đó Backend xác minh khớp span trước khi trả về.
- **Lý do**: Loại bỏ việc LLM tự bịa citation hoặc trả lời vượt ngoài ngữ cảnh được cấp quyền.
