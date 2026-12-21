# AI Evaluation Report (Số liệu thực nghiệm & Phân tích Failure Cases)

## 1. Kết quả Benchmark Song ngữ (Việt có dấu + Việt không dấu + Anh)
Chạy trực tiếp qua `python scripts/benchmark_retrieval_and_embeddings.py` trên 24 chunks (`data/mock_documents/`) và 11 truy vấn kiểm soát (`gemini-embedding-001`, 768d, `est_tokens=3013`, `est_cost_usd=$0.00048208`):

| Phương pháp | Recall@3 | Precision@3 | MRR | NDCG@3 | Avg Latency (ms) |
|---|---:|---:|---:|---:|---:|
| Lexical-only (VI NFC + AccentFold) | 0.9091 | 0.6970 | 0.9091 | 0.9091 | 2.823 |
| Vector-only (`gemini-embedding-001`) | 1.0000 | 0.8182 | 0.9545 | 0.9664 | 4.690 |
| **Hybrid RRF (`gemini-embedding-001` + Lexical)** | **1.0000** | **0.8788** | **1.0000** | **1.0000** | **4.194** |
| Hybrid RRF + `LexicalPhraseReranker` | 1.0000 | 0.8485 | 1.0000 | 1.0000 | 4.685 |

## 2. Kết quả So sánh Chunk Size, Top-K, Cache & Query Plan (`benchmark_perf_and_cost.py`)
- **Chunk Size (`top_k=3`):**
  - `300 / overlap 60` (`40 chunks`): `Recall@3=1.0000`, `MRR=1.0000`, `AvgContextTokens=222.7`, `AvgLatencyMs=3.283`
  - `500 / overlap 100` (`24 chunks`): `Recall@3=1.0000`, `MRR=1.0000`, `AvgContextTokens=373.9`, `AvgLatencyMs=2.819`
  - `800 / overlap 150` (`15 chunks`): `Recall@3=1.0000`, `MRR=1.0000`, `AvgContextTokens=555.6`, `AvgLatencyMs=2.564`
- **Top-K (`chunk_size=500`):** `k=2` (`Precision@2=0.8571`, `249.4` tokens), `k=3` (`Precision@3=0.7619`, `373.9` tokens), `k=5` (`Precision@5=0.5357`, `585.3` tokens).
- **Embedding Cache:** Cold miss `11.373 ms` (`calls=1`) → Warm hit `0.043 ms` (`calls=1`).
- **Token Budget Trimming (`max=400 tokens`):** `8 -> 2` chunks (`934 -> 250` tokens).
- **Live Neon PostgreSQL FTS `EXPLAIN ANALYZE`:** `Execution Time: 1.309 ms` (trên 24 chunks).

## 3. Kết quả Regression Gate (`abc_corp_golden_qa.json`, 10 cases)
Chạy qua `python scripts/verify_production_readiness.py`:
- `mean_recall_at_k`: **1.0000** · `mean_precision_at_k`: **0.7619** · `mean_mrr`: **1.0000** · `mean_ndcg_at_k`: **1.0000** · `abstention_accuracy`: **0.8000** · `avg_latency_ms`: **3.594 ms** · `passed_gate`: **True**.

## 4. Phân tích các trường hợp AI / Retrieval thất bại (Failure Case Analysis)
1. **Truy vấn tiếng Anh trên `Lexical-only` (`Recall@3 = 0.9091`)**: Tài liệu nguồn viết bằng tiếng Việt, nên phương pháp chỉ khớp từ vựng thất bại khi truy vấn hoàn toàn bằng tiếng Anh; `Hybrid RRF` khắc phục lên `1.0000` nhờ vector đa ngôn ngữ `gemini-embedding-001`.
2. **`LexicalPhraseReranker` giảm nhẹ `Precision@3` (`0.8788 → 0.8485`)**: Với câu hỏi tiếng Anh hoặc câu không dấu, cụm từ nguyên văn không xuất hiện trong văn bản tiếng Việt có dấu, khiến reranker từ vựng ưu tiên nhầm thứ hạng phụ trong top-3.
3. **2/3 câu `unanswerable` vượt ngưỡng `min_lexical_score = 0.25` ở tầng Retrieval-only (`abstention_accuracy = 0.80`)**: Vì câu hỏi có chứa tên công ty `"ABC Corporation"` và năm `"2026"` trùng với tài liệu chung; tầng **Evidence-first LLM Verification** phía sau đã chặn hoàn toàn bằng việc trả `{"claims": []}` → `insufficient_evidence`.
4. **Lỗi đồng bộ `tenant_id` khi `use_db=true` (đã sửa ở `604166d`)**: Phát hiện trong live smoke test khi `DEMO_TENANT_ID` khác UUID tenant trong PostgreSQL; đã khắc phục bằng `effective_user = db_user` trong `app/rag/service.py`.
