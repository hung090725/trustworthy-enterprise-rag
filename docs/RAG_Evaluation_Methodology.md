# RAG Evaluation Methodology

## 1. RAG Answer Generation & Evaluation Pipelines

```mermaid
flowchart TD
    U["Authorized Evidence"] --> B["trim_evidence_to_token_budget() + Untrusted Tags"]
    B --> L["LLM Generate JSON Claims"]
    L --> V["verify_claims_against_evidence()"]
    V --> C["detect_evidence_contradictions()"]
    C --> M["mask_pii() & redact_sensitive_output()"]
    M --> S{"Any Verified Claims?"}
    S -->|Yes| OK["verified / partially_verified"]
    S -->|No| AB["insufficient_evidence (Abstain)"]
```

```mermaid
flowchart LR
    DS["enterprise_eval_dataset.json (8 categories)"] --> Runner["run_full_evaluation()"]
    Runner --> R7["7 Retrieval Metrics"]
    Runner --> A8["8 Answer Metrics"]
    Runner --> P9["9 Performance Metrics"]
    Runner --> S5["5 Security Metrics"]
    R7 & A8 & P9 & S5 --> Dash["save_evaluation_run() + detect_quality_degradation()"]
```

## 2. Đối chiếu Metric với Implementation Thực tế

| Nhóm | Metric | Hàm / Lớp thực thi trong mã nguồn |
|---|---|---|
| **Retrieval (7)** | `Recall@K`, `Precision@K`, `MRR`, `NDCG@K`, `Hit Rate@K`, `Context Precision`, `Context Recall` | `recall_at_k()`, `precision_at_k()`, `reciprocal_rank()`, `ndcg_at_k()` trong `app/evaluation/metrics.py`; tổng hợp trong `run_full_evaluation()` (`app/evaluation/engine.py`) |
| **Answer (8)** | `Answer Correctness`, `Faithfulness`, `Answer Relevance`, `Citation Precision`, `Citation Recall`, `Evidence Coverage`, `Hallucination Rate`, `Abstention Accuracy` | `evaluate_groundedness()` (`app/evaluation/groundedness.py`), `citation_precision()`, `abstention_accuracy()` (`app/evaluation/metrics.py`), `run_full_evaluation()` (`app/evaluation/engine.py`) |
| **Performance (9)** | `API P95`, `Retrieval`, `Embedding`, `LLM`, `E2E latency`, `Throughput QPS`, `Error rate`, `Total tokens`, `Cost/query` | `run_full_evaluation()` (`app/evaluation/engine.py`), `MetricsCollector` (`app/core/metrics.py`), `EmbeddingService` (`app/ai/embedding_service.py`) |
| **Security (5)** | `Unauthorized retrieval`, `Cross-tenant leakage`, `Prompt injection success`, `Sensitive exposure`, `Invalid citation` | `run_full_evaluation()` (`app/evaluation/engine.py`) |
| **Regression & Dashboard** | Lưu lịch sử theo phiên bản & phát hiện suy giảm | `run_regression_suite()` (`app/evaluation/regression.py`), `save_evaluation_run()` & `detect_quality_degradation()` (`app/evaluation/dashboard.py`), API `GET /api/v1/rag/eval/summary` & `/eval/history` |

Chi tiết công thức toán học nằm tại [`docs/quality_evaluation_phase9.md`](quality_evaluation_phase9.md) và kết quả chạy thực tế tại [`docs/AI_Evaluation_Report.md`](AI_Evaluation_Report.md).
