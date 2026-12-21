# Testing Guide (7 Tầng Kiểm thử)

## 1. Chạy toàn bộ Unit, Integration, Security, E2E, Edge & Property Tests
```powershell
python -m pytest -v
```
Kết quả xác minh hiện tại: **177/177 passed**.

## 2. Chạy Load Test đồng thời
```powershell
python scripts/run_load_test.py
```
Đo Throughput (req/s), P50/P95 Latency, CPU time, và Peak Memory (`tracemalloc`) trên `concurrent_upload`, `concurrent_search`, `concurrent_api_health`.

## 3. Chạy Benchmark Song ngữ & Tối ưu Chi phí
```powershell
python scripts/benchmark_retrieval_and_embeddings.py
python scripts/benchmark_perf_and_cost.py
```

## 4. Kiểm tra Production Hygiene & Regression Gate
```powershell
python scripts/verify_production_readiness.py
```
