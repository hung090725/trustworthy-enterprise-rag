# Testing Guide (Chuẩn hóa Lệnh Kiểm thử)

## 1. Bộ kiểm thử tự động toàn dự án (Unit, Integration, Security, E2E, Edge, Property)
```powershell
python -m pytest -q
```
Kết quả xác minh gần nhất trên máy phát triển (Python 3.11.9): **`181 passed`**.

## 2. Kiểm chứng PostgreSQL FORCE RLS Isolation trực tiếp trên Neon DB
```powershell
python scripts/verify_rls_isolation.py
```
Xác nhận 22 bảng bật `FORCE ROW LEVEL SECURITY` và truy vấn dưới role `rag_app_user` (`NOBYPASSRLS`) cho tenant khác trả `0` dòng.

## 3. Kiểm tra Production Hygiene & Regression Gate
```powershell
python scripts/verify_production_readiness.py
```

## 4. Load Test đồng thời (CPU, Memory, P50/P95 Latency)
```powershell
python scripts/run_load_test.py
```

## 5. Benchmark Song ngữ & Chi phí / Hiệu năng
```powershell
python scripts/benchmark_retrieval_and_embeddings.py
python scripts/benchmark_perf_and_cost.py
```
