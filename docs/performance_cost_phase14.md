# Giai đoạn 14 — Performance & Cost Optimization (Số liệu đo thực tế)

> Thực thi đo bằng `python scripts/benchmark_perf_and_cost.py` trên dữ liệu thật của dự án (`data/mock_documents/` & Neon PostgreSQL). Không tối ưu theo cảm tính, không đánh đổi phân quyền hay độ chính xác.

## 1. Đo lường Chunk Size (`top_k=3`)

| `chunk_size` | `overlap` | Số chunks | Recall@3 | MRR | Avg Context Tokens | Avg Latency (ms) |
|---:|---:|---:|---:|---:|---:|---:|
| 300 | 60 | 40 | 1.0000 | 1.0000 | 222.7 | 3.397 |
| **500** | **100** | **24** | **1.0000** | **1.0000** | **373.9** | **2.776** |
| 800 | 150 | 15 | 1.0000 | 1.0000 | 555.6 | 2.832 |

- **Kết luận**: Cấu hình mặc định `500 / 100` cho độ trễ thấp nhất (`2.776 ms`) và tiết kiệm **32.7% token** so với `800 / 150` trong khi vẫn giữ `Recall@3 = 1.0000`.

## 2. Đo lường Top-K (`chunk_size=500`)

| `top_k` | Recall@K | Precision@K | Avg Context Tokens |
|---:|---:|---:|---:|
| 2 | 1.0000 | 0.8571 | 249.4 |
| **3** | **1.0000** | **0.7619** | **373.9** |
| 5 | 1.0000 | 0.5357 | 585.3 |

- **Kết luận**: `top_k=3` giữ đủ ngữ cảnh đa nguồn mà không làm phình chi phí token như `top_k=5` (`585.3 tokens`).

## 3. Embedding LRU Cache & Token Budget Trimming

- **Embedding Cache (10 queries, `768d`)**: Cold miss `11.206 ms` → Warm hit `0.045 ms` (giảm **99.6% độ trễ**, `0` lần gọi lại provider).
- **Token Budget Trimming (`trim_evidence_to_token_budget`, `max=400 tokens`)**: Giảm từ `8 chunks (934 tokens)` xuống `2 chunks (250 tokens)` (tiết kiệm **73.2% token** cho LLM context).

## 4. PostgreSQL Query Plan (`EXPLAIN (ANALYZE, BUFFERS)` trên Neon)

- Truy vấn `to_tsvector('simple', coalesce(content, '')) @@ plainto_tsquery('simple', 'nghỉ phép') LIMIT 5` đạt **`Execution Time: 2.713 ms`** (`Buffers: shared read=3`). Với 24 chunks hiện tại, PostgreSQL optimizer chọn `Seq Scan` nhanh hơn Index Scan và sẽ tự chuyển sang `GIN` (`ix_document_chunks_content_fts_gin`) / `HNSW` (`ix_embeddings_vector_hnsw`) khi tập dữ liệu tăng lên.
