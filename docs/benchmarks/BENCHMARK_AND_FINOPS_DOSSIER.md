# Reproducible Benchmark & FinOps Dossier

Tài liệu tổng hợp toàn bộ kết quả đo kiểm định lượng tái lập được chỉ bằng **1 dòng lệnh**:
```bash
make benchmark && make redteam
```

## Danh mục Báo cáo & Tập dữ liệu Đo kiểm
1. **Cổng Nghiệm thu 6 Trụ cột Production**: [../RELEASE_ACCEPTANCE_GATES_6_PILLARS.md](../RELEASE_ACCEPTANCE_GATES_6_PILLARS.md) (`scripts/verify_release_gates_6_pillars.py` — 6/6 Trụ cột **ĐẠT**).
2. **Báo cáo Đo kiểm 40 Câu & Slide Bảo vệ `.pptx`**: [../PHASE3_EVALUATION_AND_ROI_REPORT.md](../PHASE3_EVALUATION_AND_ROI_REPORT.md) & [../FPT_Phase3_Defense_Deck.pptx](../FPT_Phase3_Defense_Deck.pptx).
3. **Mô hình Tài chính TCO – ROI & Độ nhạy**: [../ENTERPRISE_TCO_ROI_SENSITIVITY_MODEL.md](../ENTERPRISE_TCO_ROI_SENSITIVITY_MODEL.md) (`calculate_enterprise_tco_roi()`).
4. **Tập dữ liệu Vàng Đa ngôn ngữ VI/EN/JA**:
   - `data/eval/abc_corp_golden_qa.json`
   - `data/eval/enterprise_eval_dataset.json`
   - `data/eval/fpt_phase3_benchmark_40.json` (40 câu)
   - `data/eval/multilingual_golden_150.json` (150 câu Việt–Anh–Nhật)
5. **Kịch bản Load Test & So sánh Embedding theo BU**:
   - `scripts/run_load_test.py`
   - `scripts/benchmark_perf_and_cost.py`
   - `scripts/benchmark_retrieval_and_embeddings.py`
