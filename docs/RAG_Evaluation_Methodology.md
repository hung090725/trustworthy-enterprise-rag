# RAG Evaluation Methodology

## 1. RAG Answer Generation Pipeline

```mermaid
flowchart TD
    U["Authorized Evidence"] --> B["Build Prompt (Token Budget + Untrusted Tags)"]
    B --> L["LLM Generate JSON Claims"]
    L --> V["Verify Evidence ID & Exact Quote Span"]
    V --> C["Detect Numeric & Semantic Contradictions"]
    C --> M["Redact Secrets & Mask PII"]
    M --> S{"Any Verified Claims?"}
    S -->|Yes| OK["verified / partially_verified"]
    S -->|No| AB["insufficient_evidence (Abstain)"]
```

## 2. Evaluation Pipeline (29 Chỉ số)

```mermaid
flowchart LR
    DS["Dataset 8 Categories (enterprise_eval_dataset.json)"] --> Runner["run_full_evaluation()"]
    Runner --> R7["7 Retrieval Metrics"]
    Runner --> A8["8 Answer Metrics"]
    Runner --> P9["9 Performance Metrics"]
    Runner --> S5["5 Security Metrics"]
    R7 & A8 & P9 & S5 --> Dash["save_evaluation_run() + detect_quality_degradation()"]
```

Chi tiết công thức toán học của toàn bộ 29 chỉ số được tài liệu hóa tại [`docs/quality_evaluation_phase9.md`](quality_evaluation_phase9.md). Mọi đánh giá phải chạy từ dữ liệu thực tế hoặc giả lập có kiểm soát, không tự tạo số liệu minh họa.
