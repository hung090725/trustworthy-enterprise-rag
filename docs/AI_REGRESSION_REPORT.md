# AI Regression Report (Phase 6)

## 1. Ngưỡng Chặn Hồi quy (Regression Gate)
Định nghĩa tại `RegressionThresholds` (`app/evaluation/regression.py`):
- `min_recall_at_k >= 0.70`
- `min_mrr >= 0.70`
- `min_abstention_accuracy >= 0.80`

**Nguyên tắc:** Một thay đổi giúp câu trả lời trôi chảy hơn nhưng làm giảm độ chính xác bằng chứng (`citation_precision`, `faithfulness`) hoặc giảm `abstention_accuracy` sẽ **bị chặn (`passed_gate = False`)**.

## 2. Kết quả Regression Mới Nhất (Đã xác minh)
Chạy qua `python scripts/verify_production_readiness.py` trên `abc_corp_golden_qa.json`:
- `total_cases`: `10` (`answerable_cases: 7`, `unanswerable_cases: 3`)
- `mean_recall_at_k`: **1.0**
- `mean_precision_at_k`: **0.7619**
- `mean_mrr`: **1.0**
- `mean_ndcg_at_k`: **1.0**
- `abstention_accuracy`: **0.8**
- `passed_gate`: **True**

Cơ chế so sánh lịch sử theo phiên bản và phát hiện suy giảm chất lượng (`detect_quality_degradation()`) được cung cấp tại `app/evaluation/dashboard.py` và `GET /api/v1/rag/eval/history`.
