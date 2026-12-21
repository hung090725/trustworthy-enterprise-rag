# Giai đoạn 5 & 6 — Embedding Engineering & Enterprise Retrieval Engine

## 1. Kiến trúc Embedding Engineering (`app/ai/`)

- **Interface & Swappable Providers**: `EmbeddingProvider` protocol dùng chung cho `GeminiClient` (`gemini-embedding-001`, cố định `output_dimensionality=768`, `store=False`) và `OllamaClient` (`nomic-embed-text`, timeout + exponential backoff retry cho `429`/`5xx`).
- **Điều phối độc lập (`app/ai/embedding_service.py`)**:
  - **Batch processing**: chia nhóm `batch_size` cấu hình được.
  - **LRU Cache**: khóa theo `(model_name, model_version, dimension, sha256(text))` để giảm chi phí & độ trễ lặp lại.
  - **Rate Limiter**: `SlidingWindowRateLimiter` kiểm soát số call/phút (RPM).
  - **Cost & Quota Guard**: ước tính token (`estimate_token_count`) và chi phí USD, chặn batch vượt `max_tokens_per_call`.
  - **Dimension & Health Check**: kiểm tra kích thước vector & NaN/Inf trước khi lưu DB; ném `AIProviderError` rõ ràng khi provider gián đoạn.
  - **Re-embedding có phiên bản**: `reembed_tenant_chunks()` đánh dấu `is_active=False` ở `ChunkEmbedding` cũ và ghi bản mới (`model_name`, `model_version`) mà không làm mất lịch sử.

## 2. Kiến trúc Enterprise Retrieval Engine (`app/retrieval/` & `alembic/`)

- **Vector Search**: Cosine distance (`<=>`) trên `pgvector` HNSW index + ngưỡng `min_vector_score` + `Top-K`.
- **Vietnamese-aware Full-Text & Lexical Search**:
  - PostgreSQL FTS (`alembic/versions/0004_fts_tsvector_gin.py`): `GIN` index trên `to_tsvector('simple', coalesce(content, ''))` kết hợp `ts_rank_cd` và `pg_trgm` (`similarity`).
  - Tiếng Việt có dấu & không dấu (`strip_vietnamese_accents()`): xử lý cả `đ/Đ -> d` và dấu tổ hợp NFD, ưu tiên khớp có dấu và thu hồi truy vấn thiếu dấu.
- **Hybrid Search + Metadata Filtering + Reranking**:
  - Hợp nhất Vector + Lexical/FTS bằng **Reciprocal Rank Fusion (RRF)** và tinh chỉnh bằng `LexicalPhraseReranker`.
  - Đánh giá định lượng trong `app/evaluation/metrics.py` và `scripts/benchmark_retrieval_and_embeddings.py`: `Recall@K`, `Precision@K`, `MRR`, `NDCG@K`, `Avg Latency (ms)`.
- **Retrieval Security (Critical)**:
  - Mọi lọc `tenant_id`, `classification`, `department`, `DocumentAccessGrant` và RLS PostgreSQL đều thực thi **TRƯỚC** bước tính điểm và chọn Top-K; không dựa vào system prompt để phân quyền.

## 3. Kết quả Benchmark Thực Tế (Song ngữ Việt có dấu + Không dấu + Anh)

Chạy bằng `python scripts/benchmark_retrieval_and_embeddings.py` trên 24 chunks (`data/mock_documents/`) và 11 truy vấn kiểm soát (`gemini-embedding-001`, 768d, 3.013 tokens ước tính):

| Phương pháp | Recall@3 | Precision@3 | MRR | NDCG@3 | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|
| Lexical-only (VI NFC + AccentFold) | 0.9091 | 0.6970 | 0.9091 | 0.9091 | 2.780 |
| Vector-only (`gemini-embedding-001`) | 1.0000 | 0.8182 | 0.9545 | 0.9664 | 5.570 |
| **Hybrid RRF (`gemini-embedding-001` + Lexical)** | **1.0000** | **0.8788** | **1.0000** | **1.0000** | **4.907** |
| Hybrid RRF + `LexicalPhraseReranker` | 1.0000 | 0.8485 | 1.0000 | 1.0000 | 4.852 |

- **Kết luận thực nghiệm**:
  - `Hybrid RRF` đạt hiệu năng tốt nhất tổng thể (`Recall@3=1.0000`, `MRR=1.0000`, `NDCG@3=1.0000`, `Precision@3=0.8788`) và khắc phục được điểm yếu của `Lexical-only` trên truy vấn tiếng Anh chéo ngôn ngữ (`Recall@3=0.9091`).
  - `LexicalPhraseReranker` **không tự động cải thiện mọi trường hợp**: trên truy vấn tiếng Anh / không dấu, `Precision@3` giảm nhẹ (`0.8788 -> 0.8485`) do không khớp cụm từ nguyên văn, chứng minh cần đo lường định lượng trước khi bật reranker.

