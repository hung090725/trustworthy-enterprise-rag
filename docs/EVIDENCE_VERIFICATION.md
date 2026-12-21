# Evidence & Citation Verification (Phase 4)

## 1. Quy trình Kiểm chứng Backend (`app/rag/evidence_first.py`)
Mọi claim do LLM đề xuất đều phải vượt qua `verify_claims_against_evidence()`:
1. **Authorized Context Check:** `claim.evidence_id` phải nằm trong tập chunk đã được xác minh quyền ở bước retrieval (từ chối ID do LLM tự bịa bằng lý do `cited_evidence_not_in_authorized_context`).
2. **Verbatim Quote & Span Check:** `_find_quote_span()` chuẩn hóa Unicode NFC và kiểm tra `claim.quote` có xuất hiện nguyên văn trong `source_chunk.content`, tính vị trí `abs_start..abs_end` (`source_location`).
3. **Direct vs. Inferred Tagging:** Phân biệt `direct_evidence` và `inferred`.
4. **Contradiction Detection:** `detect_evidence_contradictions()` phát hiện xung đột số liệu (ngày/giờ/%/tiền tệ) hoặc cặp cực tính (`được phép` vs `không được phép`) giữa các nguồn khác nhau.
5. **Abstention & Output Redaction:** Nếu `verified_claims` rỗng → trả `status="insufficient_evidence"`; mọi đầu ra đều qua `mask_pii()` và `redact_sensitive_output()`.
