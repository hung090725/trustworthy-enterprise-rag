# Retrieval & Reranking Design (Phase 4)

## 1. Hybrid Retrieval (`app/retrieval/hybrid.py`, `app/db/repository.py`)
- **Vector Search:** Cosine similarity trên `pgvector` (`VECTOR(768)`, index HNSW `ix_embeddings_vector_hnsw`, `m=16`, `ef_construction=64`).
- **Full-Text Search:** PostgreSQL `tsvector` + GIN (`ix_document_chunks_content_tsv`) kết hợp `pg_trgm` và bộ tách từ tiếng Việt chuẩn NFC + Accent-Fold (`strip_vietnamese_accents()`).
- **Reciprocal Rank Fusion (RRF):** Kết hợp thứ hạng vector và lexical (`rrf_score`), lọc ngưỡng (`min_vector_score`, `min_lexical_score`) và pushdown SQL trên PostgreSQL.
- **Duplicate Elimination:** `deduplicate_evidence_candidates()` loại bỏ chunk trùng `evidence_id` hoặc trùng `(source_file, normalized_content)` trước khi dựng prompt.

## 2. Reranking & Fallback (`app/retrieval/reranker.py`, `app/rag/service.py`)
- **Reranker hiện tại:** `LexicalPhraseReranker` cộng thưởng cụm từ chính xác (`+0.05`) và bigram (`+0.03`).
- **Đánh giá thực nghiệm (`benchmark_retrieval_and_embeddings.py`):** Trên tập song ngữ Việt–Anh, `Hybrid RRF` đạt `Precision@3=0.8788, MRR=1.0, NDCG@3=1.0`, trong khi `LexicalPhraseReranker` đạt `Precision@3=0.8485` (giảm nhẹ ở truy vấn cross-lingual Anh–Việt). Do đó hệ thống giữ reranker nhẹ, không bổ sung cross-encoder nặng nếu chưa chứng minh cải thiện thực tế.
- **Fallback:** Trong `ask_question()`, nếu reranker gặp lỗi bất kỳ, hệ thống tự fallback về thứ hạng Hybrid RRF (`hits[:top_k]`) thay vì làm sập request.
