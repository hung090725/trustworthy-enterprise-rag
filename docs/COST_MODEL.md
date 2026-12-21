# Cost Model & Pricing Assumptions (Phase 13)

## 1. Nguyên tắc Hạch toán Chi phí
- Không gán cứng mọi chi phí bằng `0.0`: phân biệt rõ **chi phí API thực trả (`actual_billed_usd`)**, **hạn mức miễn phí (`free_tier_quota`)**, **suy luận cục bộ (`local_inference`)** và **chi phí hạ tầng ước tính (`estimated_infra_cost_usd`)**.
- Có thể ghi đè đơn giá theo môi trường thực tế qua biến môi trường: `EMBEDDING_API_COST_PER_1M_USD`, `EMBEDDING_INFRA_COST_PER_1M_USD`, `LLM_INPUT_COST_PER_1M_USD`, `LLM_OUTPUT_COST_PER_1M_USD`, `LLM_INFRA_COST_PER_1M_USD`.

## 2. Bảng Quy tắc Đơn giá Cấu hình (`app/ai/embedding_service.py`, `app/ai/cost_accounting.py`)

| Thành phần | Provider / Model | Billing Mode | API Cost (/1M tokens) | Infra Cost (/1M tokens) | Ghi chú nguồn & giả định |
|---|---|---|---:|---:|---|
| Embedding | `gemini` / `gemini-embedding-001` (`v1`, `online_query`) | `free_tier_quota` / `paid_api` | `$0.15` | `$0.01` | Đơn giá giả định quy đổi production; bản dev miễn phí theo quota |
| Embedding | `gemini` / `gemini-embedding-001` (`v1`, `batch_ingestion`) | `free_tier_quota` / `paid_api` | `$0.075` | `$0.01` | Batch ingestion |
| Embedding | `ollama` / `nomic-embed-text` (`v1`) | `local_inference` | `$0.00` | `$0.025` | 0 phí API ngoài; tính khấu hao compute nội bộ |
| LLM | `gemini` / `gemini-3.5-flash-lite` (`v1`) | `free_tier_quota` | In `$0.075` / Out `$0.30` | `$0.01` | `actual_billed_usd=0.0` dưới free quota, `estimated_total_cost_usd` phản ánh chi phí quy đổi |
| LLM | `ollama` / `qwen2.5:7b` (`local`) | `local_inference` | `$0.00` | `$0.05` | Chạy local/on-premise, tính chi phí compute |

*Lưu ý: Các con số mặc định là tham số ước tính cấu hình trong mã nguồn để theo dõi xu hướng chi phí và cần cập nhật theo bảng giá hợp đồng thực tế khi triển khai production.*
