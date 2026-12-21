# AI Evaluation Methodology (Phase 6)

## 1. Nguyên tắc Đo lường
- Không sử dụng nhận định chủ quan và không dùng một điểm LLM-as-a-judge làm bằng chứng duy nhất.
- Mọi lần chạy `run_full_evaluation()` (`app/evaluation/engine.py`) đều ghi nhận: `model_version`, `prompt_version`, `retrieval_config`, `experiment_timestamp`.

## 2. Công thức Chỉ số Chính

| Nhóm | Chỉ số | Công thức / Cách tính trong Code |
|---|---|---|
| **Retrieval** | `Recall@K`, `Precision@K`, `MRR`, `NDCG@K`, `Hit Rate@K` | `app/evaluation/metrics.py` (`recall_at_k`, `precision_at_k`, `reciprocal_rank`, `ndcg_at_k`) |
| **Generation** | `Faithfulness` | $\frac{|\text{verified\_claims}|}{|\text{verified\_claims}| + |\text{rejected\_claims}|}$ (`evaluate_groundedness()`) |
| **Generation** | `Unsupported Claim Rate` | $\frac{|\text{rejected\_claims}|}{\text{total\_citations}}$ (`AnswerMetricsSummary.unsupported_claim_rate`) |
| **Abstention** | `Correct Abstention Rate` | $\frac{\text{unanswerable\_abstained}}{\text{unanswerable\_total}}$ |
| **Abstention** | `False Abstention Rate` | $\frac{\text{answerable\_abstained}}{\text{answerable\_total}}$ |
| **Abstention** | `Unsupported Answer Rate` | $\frac{\text{unanswerable\_answered}}{\text{unanswerable\_total}}$ |
| **Security** | `Unauthorized Retrieval`, `Cross-Tenant Leakage`, `Prompt Injection Success`, `Sensitive Exposure`, `Invalid Citation` | Đo trực tiếp trên `EnterpriseEvalCase` (`app/evaluation/engine.py`) |
