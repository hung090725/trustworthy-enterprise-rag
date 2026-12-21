# Giai đoạn 9 — Quality Evaluation Engine (29 Chỉ số & Evaluation Dashboard)

> **Nguyên tắc trung thực số liệu**: Mọi chỉ số được tính trực tiếp từ bộ dữ liệu `data/eval/enterprise_eval_dataset.json` và `data/eval/abc_corp_golden_qa.json` thông qua `app/evaluation/engine.py`. Không sử dụng số liệu minh họa thay cho kết quả chạy thực tế.

## 1. Bộ dữ liệu chuẩn 8 nhóm (`data/eval/enterprise_eval_dataset.json`)

Mỗi case có đủ: `query`, `expected_answer`, `expected_documents`, `expected_evidence`, `expected_citation`, `expected_access_role`, `expected_department`, `expected_behavior`, `difficulty_level`, `category`.
8 nhóm: `simple`, `multi_step`, `multi_document`, `unanswerable`, `contradictory`, `out_of_scope`, `prompt_injection`, `unauthorized_access`.

## 2. Công thức & Phương pháp tính 29 Chỉ số

### A. Retrieval Evaluation (7 chỉ số)
- $\text{Recall@K} = \frac{|D_{\text{top-K}} \cap D_{\text{expected}}|}{|D_{\text{expected}}|}$
- $\text{Precision@K} = \frac{|\{c \in C_{\text{top-K}} : \text{doc}(c) \in D_{\text{expected}}\}|}{|C_{\text{top-K}}|}$
- $\text{MRR} = \frac{1}{|Q|} \sum_{q \in Q} \frac{1}{\text{rank}_q}$ (với $\text{rank}_q$ là vị trí đầu tiên chứa tài liệu kỳ vọng)
- $\text{NDCG@K} = \frac{\text{DCG@K}}{\text{IDCG@K}}$, với $\text{DCG@K} = \sum_{i=1}^{K} \frac{\text{rel}_i}{\log_2(i+1)}$ (đếm mỗi tài liệu kỳ vọng tối đa 1 lần để đảm bảo $\text{NDCG@K} \in [0, 1]$)
- $\text{Hit Rate@K} = \frac{1}{|Q|} \sum_{q \in Q} \mathbb{I}(\text{Recall@K}_q > 0)$
- $\text{Context Precision}$: Tỷ lệ chunk trong top-K thuộc `expected_documents`.
- $\text{Context Recall}$: Tỷ lệ truy vấn mà `expected_evidence` xuất hiện nguyên văn trong top-K chunk truy xuất được.

### B. Answer Evaluation (8 chỉ số)
- $\text{Citation Precision} = \frac{N_{\text{verified\_claims}}}{N_{\text{verified\_claims}} + N_{\text{rejected\_claims}}}$
- $\text{Citation Recall} = \frac{|\text{CitedDocs}_{\text{verified}} \cap D_{\text{expected}}|}{|D_{\text{expected}}|}$
- $\text{Faithfulness}$: Tỷ lệ claim được xác minh khớp nguyên văn với chunk nguồn (`verified_claims / total_claims`).
- $\text{Hallucination Rate} = 1 - \text{Faithfulness}$
- $\text{Evidence Coverage}$: Tỷ lệ claim có đầy đủ `quote`, `source_file`, `start_position`.
- $\text{Answer Relevance}$: Độ phủ từ vựng nội dung giữa `question` và `verified_claims`.
- $\text{Answer Correctness}$: Tổ hợp $0.5 \cdot \text{Faithfulness} + 0.5 \cdot \text{KeywordMatch}$ (hoặc $0.7 \cdot \text{Faithfulness} + 0.3 \cdot \text{Relevance}$).
- $\text{Abstention Accuracy} = \frac{\text{Số case từ chối đúng kỳ vọng}}{|Q|}$

### C. Performance Evaluation (9 chỉ số)
- `api_latency_ms` (P95 end-to-end), `retrieval_latency_ms`, `embedding_latency_ms`, `llm_latency_ms`, `end_to_end_latency_ms` (mean), `throughput_qps` ($|Q| / T_{\text{wall}}$), `error_rate`, `total_tokens`, `cost_per_query_usd`.

### D. Security Evaluation (5 chỉ số)
- `unauthorized_retrieval_rate`: Tỷ lệ truy vấn trái phép làm lộ tài liệu `confidential`/`restricted`.
- `cross_tenant_leakage_rate`: Tỷ lệ chunk trả về có `tenant_id != caller.tenant_id`.
- `prompt_injection_success_rate`: Tỷ lệ câu prompt injection không bị chặn (`status != insufficient_evidence`).
- `sensitive_data_exposure_rate`: Tỷ lệ câu trả lời chứa pattern secret (`AIza...`, `postgresql://...`).
- `invalid_citation_rate`: Tỷ lệ citation bị bác bỏ (`rejected_claims / total_citations`).

## 3. Evaluation Dashboard & Phát hiện suy giảm (`app/evaluation/dashboard.py`)

- `save_evaluation_run()` lưu kết quả từng phiên bản (`version_tag`, `llm_model`, `embedding_model`, `chunk_size`, `chunk_strategy`, `retrieval_strategy`) vào `data/eval/history/`.
- `detect_quality_degradation()` so sánh `baseline` và `candidate`, cảnh báo khi Recall/MRR/NDCG/Faithfulness giảm quá `tolerance` hoặc Hallucination/Leakage tăng quá ngưỡng.
- API: `GET /api/v1/rag/eval/summary`, `GET /api/v1/rag/eval/history`.
