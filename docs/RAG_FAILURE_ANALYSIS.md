# RAG Failure Analysis (Phase 4)

## Bảng Kịch bản Lỗi & Cơ chế Phòng vệ đã Kiểm thử

| Kịch bản Lỗi | Cơ chế xử lý trong mã nguồn | Kết quả kiểm chứng |
|---|---|---|
| Không có tài liệu khớp / Empty retrieval | `retrieve_authorized_hybrid()` trả rỗng → `insufficient_evidence` | `VERIFIED` (`test_phase4_advanced_rag.py`) |
| Tài liệu mâu thuẫn (Conflicting docs) | `detect_evidence_contradictions()` gắn `has_contradiction=True` + `[Cảnh báo mâu thuẫn]` | `VERIFIED` (`test_phase4_advanced_rag.py`) |
| Tài liệu trùng lặp (Duplicate chunks) | `deduplicate_evidence_candidates()` loại trùng theo ID & nội dung chuẩn hóa | `VERIFIED` (`test_phase4_advanced_rag.py`) |
| Cắt ngữ cảnh vượt token budget | `select_evidence_within_budget()` ghi nhận `omitted_evidence_count` & cảnh báo trong câu trả lời | `VERIFIED` (`test_phase4_advanced_rag.py`) |
| Citation giả / quote sai | `verify_claims_against_evidence()` đẩy vào `rejected_claims`, không đưa vào `answer` | `VERIFIED` (`test_rag_core.py`, `test_phase4_advanced_rag.py`) |
| Prompt Injection trực tiếp / gián tiếp | `contains_prompt_injection()` + `sanitize_untrusted_evidence()` + `<untrusted_document_evidence>` | `VERIFIED` (`test_phase7_8_security_and_grounded.py`) |
| Tiếng Việt có dấu / không dấu / Anh | NFC normalize + `strip_vietnamese_accents()` + `gemini-embedding-001` | `VERIFIED` (`benchmark_retrieval_and_embeddings.py`) |
| Lỗi Reranker | Fallback `hits[:top_k]` về thứ hạng Hybrid RRF | `VERIFIED` (`test_phase4_advanced_rag.py`) |
| Lỗi Embedding / LLM Provider | Circuit breaker + `LLMUnavailableError` (`503`), không lộ stack trace | `VERIFIED` (`test_phase4_advanced_rag.py`) |
