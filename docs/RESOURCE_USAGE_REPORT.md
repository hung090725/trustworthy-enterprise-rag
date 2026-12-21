# Resource Usage & Performance Report (Phase 10 & Phase 13)

## 1. Kết quả Load Test Đồng thời (`python scripts/run_load_test.py`)
Chạy thực tế với `concurrency=8`, `total_requests=24`:

| Kịch bản | Failures | Throughput (RPS) | P50 (ms) | P95 (ms) | CPU Time (ms) | Peak Memory (KB) |
|---|---:|---:|---:|---:|---:|---:|
| `concurrent_upload` | `0` | `31.22` | `107.166` | `572.182` | `750.00` | `2170.60` |
| `concurrent_search` | `0` | `68.09` | `27.248` | `84.207` | `359.38` | `114.87` |
| `concurrent_api_health` | `0` | `105.29` | `69.904` | `88.265` | `296.88` | `734.63` |

## 2. Kết quả Tối ưu & Chi phí Thực tế
- **Embedding Benchmark (`benchmark_retrieval_and_embeddings.py`):** `3,013` tokens cho 11 truy vấn + 24 chunks → `est_cost_usd=$0.00048208`.
- **Embedding Cache (`benchmark_perf_and_cost.py`):** Cold miss `11.373 ms` → Warm hit `0.043 ms` (giảm lặp gọi provider).
- **Token Budget Trimming:** Giới hạn `max_context_tokens` tránh phình context LLM và báo cáo minh bạch `omitted_evidence_count`.
- **Neon PostgreSQL Query Plan:** `EXPLAIN ANALYZE` FTS đạt `1.309 ms` trên tập mẫu 24 chunks; connection pool cấu hình `pool_pre_ping=True`, `pool_recycle=1800`.
- **Container Limits (`docker-compose.yml`):** Đặt `mem_limit: 1g`, `memswap_limit: 1g` cho cả `postgres` và `api` (giảm rủi ro Linux OOM Killer). *(Lưu ý: `docker compose up` chưa chạy trực tiếp tại máy Windows do chưa cài Docker Desktop).*
