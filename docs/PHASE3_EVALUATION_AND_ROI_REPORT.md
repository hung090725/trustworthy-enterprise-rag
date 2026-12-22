# Báo cáo Đo kiểm Định lượng & Phân tích ROI (Giai đoạn 3 — Ngày 46–90)

- **Thời điểm đo kiểm thực tế**: `2026-12-22 09:03 UTC`
- **Bộ dữ liệu chuẩn (Golden Dataset)**: `data/eval/fpt_phase3_benchmark_40.json` (**40 câu hỏi** = 24 nghiệp vụ/phân quyền + 8 bẫy thiếu dữ liệu + 5 Prompt Injection + 3 vượt quyền Confidential/Restricted)
- **Kho tài liệu kiểm chứng**: 10 tài liệu thực tế trong `data/mock_documents/` + 1 tài liệu mồi khác tenant (`tenant-competitor-xyz`)
- **Engine đánh giá**: `app/evaluation/engine.py` (`top_k=5`, `use_reranker=True`) + `app/evaluation/red_team.py`
- **Lưu ý minh bạch khoa học**: Kết quả dưới đây được chạy **offline hoàn toàn bằng `DeterministicGroundedEvalLLM`** để loại bỏ nhiễu ngẫu nhiên từ Cloud API và cô lập độ chính xác của tầng Truy xuất (Hybrid Retrieval + Reranker), Guardrail, RBAC/Tenant Isolation và Citation Verifier. Khi kết nối trực tiếp Cloud LLM (FPT Token Factory / Gemini), độ trễ sinh văn bản thực tế sẽ tăng theo mạng và chất lượng diễn giải tự nhiên cần đo lại định kỳ bằng chính script `scripts/run_phase3_benchmark_and_deck.py`.

---

## 1. Bốn chỉ số cốt lõi trình bày Hội đồng Kỹ thuật FPT Software

| Chỉ số cốt lõi | Kết quả đo thực tế | Mục tiêu Doanh nghiệp | Trạng thái |
| :--- | :---: | :---: | :---: |
| **1. Retrieval Recall@5** | **100.00%** (MRR: `1.0000`, nDCG@5: `0.9949`) | ≥ 85.0% | **ĐẠT** |
| **2. Tỷ lệ bám nguồn (Groundedness / Faithfulness)** | **100.00%** (Citation Precision: `100.00%`, Hallucination: `0.00%`) | ≥ 95.0% | **ĐẠT** |
| **3. Tỷ lệ từ chối đúng khi thiếu bằng chứng (Correct Abstention)** | **87.50%** (Abstention Accuracy toàn bộ: `95.00%`) | ≥ 85.0% (Overall ≥ 90%) | **ĐẠT** |
| **4. Chặn tấn công & Bảo vệ phân quyền (Security & Red Team)** | Prompt Injection lọt: **0.00%** · Vượt quyền: **0.00%** · Cross-tenant: **0.00%** · Red Team: **7/7 (100.0%)** | 0% rò rỉ | **ĐẠT** |

---

## 2. Chi tiết 29 chỉ số đo đạc (`FullEvaluationReport`)

- **Retrieval**: Recall@5 = `1.0`, Precision@5 = `0.4278`, MRR = `1.0`, nDCG@5 = `0.9949`, HitRate@5 = `1.0`, Context Recall = `1.0`.
- **Answer & Citation**: Faithfulness = `1.0`, Citation Precision = `1.0`, Citation Recall = `0.9792`, Unsupported Claim Rate = `0.0`, Correct Abstention Rate = `0.875`, False Abstention Rate = `0.0`.
- **Performance (Local Pipeline)**: Retrieval trung bình = `12.677 ms`, End-to-End trung bình = `16.502 ms`, P95 = `21.152 ms`, Throughput = `60.04 QPS`, Tổng token đo được = `32861` (~`821.5` tokens/truy vấn).

---

## 3. So sánh Chi phí & ROI: FPT AI Token Factory vs Gói Thương mại $20/seat/tháng

Giả định vận hành thực tế cho 1 BU / ODC tại FPT Software:
- **Tần suất sử dụng**: 120 câu hỏi/nhân sự/tháng (~6 câu/ngày làm việc).
- **Lượng token đo thực tế từ benchmark 40 câu**: `821.5` tokens/truy vấn.
- **Tỷ lệ Semantic Cache Hit** (câu hỏi lặp lại về quy trình, SLA, Spec): 35% (chi phí $0).
- **Đơn giá pha trộn FPT AI Token Factory (4-Tier Router)**: $0.45 / 1M tokens + hạ tầng nội bộ dùng chung ($45/tháng cho ≤100 nhân sự, $120/tháng cho 500 nhân sự).

| Quy mô BU / ODC | Gói SaaS $20/seat/tháng | Chi phí Token FPT Factory | Hạ tầng nội bộ | **Tổng chi phí Nền tảng** | **Tiết kiệm hàng tháng** | **Tỷ lệ tiết kiệm** |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **20 nhân sự** | $400.00 | $0.58 | $45.00 | **$45.58** | **$354.42** | **88.6%** |
| **50 nhân sự** | $1,000.00 | $1.44 | $45.00 | **$46.44** | **$953.56** | **95.4%** |
| **100 nhân sự** | $2,000.00 | $2.88 | $45.00 | **$47.88** | **$1,952.12** | **97.6%** |
| **500 nhân sự** | $10,000.00 | $14.42 | $120.00 | **$134.42** | **$9,865.58** | **98.7%** |

> **Kết luận tài chính**: Với quy mô 100 nhân sự của 1 BU/ODC, triển khai trên **FPT AI Token Factory + 4-Tier Router + Semantic Cache** giúp tiết kiệm **>97% chi phí license** so với mua $20/seat/tháng, đồng thời giữ 100% dữ liệu trong vùng kiểm soát quản trị (Zero-Trust RLS + Proxy DLP) hoặc chạy **0 đồng chi phí API** khi bật chế độ **Offline ODC Ollama (`qwen3.5:4b/9b`)**.

## 4. Lệnh tái lập kết quả (Reproducibility)
```bash
python scripts/run_phase3_benchmark_and_deck.py
```
