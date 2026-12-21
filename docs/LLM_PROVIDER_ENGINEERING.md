# LLM & Provider Engineering (Phase 5)

## 1. So sánh & Đánh đổi Lựa chọn Model

| Tiêu chí | Gemini Free API (`gemini-3.5-flash-lite` / `gemini-embedding-001`) | Ollama Local (`qwen2.5:7b` / `nomic-embed-text`) |
|---|---|---|
| **Hạ tầng máy trạm** | 0 MB RAM/GPU cục bộ, phù hợp máy phổ thông | Cần 4–8 GB RAM/VRAM, chạy on-premise |
| **Chất lượng Tiếng Việt** | Hiểu tiếng Việt có dấu/không dấu và JSON schema ổn định | Tốt ở bản 7B, bản 0.5B–1.5B dễ lệch schema |
| **Embedding Dimension** | Cố định `768` (`output_dimensionality=768`) | `768` (`nomic-embed-text`) |
| **Quyền riêng tư** | Chỉ dùng với dữ liệu giả lập/được phép lên Cloud API | Toàn bộ dữ liệu giữ nội bộ mạng doanh nghiệp |

## 2. Cơ chế Tin cậy & Kiểm soát Đầu ra
- **Abstraction:** `EmbeddingProvider` và `LLMProvider` (`app/ai/ollama_client.py`), khởi tạo tập trung tại `app/ai/factory.py` (`@lru_cache`).
- **Timeout & Retry giới hạn:** `GeminiClient` (`timeout=30_000ms`, `max_retries` cấu hình, backoff + jitter chỉ cho `{429, 500, 502, 503, 504}`); `OllamaClient` (`timeout_seconds=30.0`, `max_retries=2`).
- **Circuit Breaker:** `embedding_circuit_breaker` và `llm_circuit_breaker` (`app/core/resilience.py`) ngắt mạch khi lỗi liên tiếp, trả `503 LLMUnavailableError`.
- **Structured Output Validation:** `parse_claim_drafts()` (`app/rag/evidence_first.py`) dùng Pydantic `_StrictClaimsEnvelope` (`extra="forbid"`) để từ chối JSON thiếu `claims`, thiếu `statement`/`evidence_id`/`quote`, thừa trường lạ hoặc JSON bị cắt cụt (`422 LLMOutputError`).
- **Cost & Version Tracking:** `EmbeddingService` (`app/ai/embedding_service.py`) tách riêng `api_cost_per_1m_tokens_usd` và `infra_cost_per_1m_tokens_usd` theo `model_name`, `model_version`, `workload_type`.
