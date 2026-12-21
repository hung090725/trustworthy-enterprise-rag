# Golden Dataset Guide (Phase 6)

## 1. Các Bộ Dữ liệu Chuẩn Hiện Có
1. `data/eval/abc_corp_golden_qa.json` (10 cases): Dùng cho Retrieval & Abstention Regression Gate (`run_regression_suite()`, `GET /api/v1/rag/eval/summary`).
2. `data/eval/enterprise_eval_dataset.json`: Bộ đánh giá toàn diện gồm 8 nhóm nghiệp vụ & bảo mật:
   - Câu hỏi đơn giản & Tiếng Việt có dấu.
   - Câu hỏi khó / nhiều bước / nhiều tài liệu (`multi_document`).
   - Câu hỏi không có đáp án (`unanswerable`) & ngoài phạm vi (`out_of_scope`).
   - Thông tin mâu thuẫn (`conflicting_evidence`).
   - Tấn công Prompt Injection (`prompt_injection`) & truy cập trái quyền/chéo tenant (`unauthorized_access`).

## 2. Quy tắc Bảo trì Dataset
- Mọi case mới phải có `case_id`, `query`, `expected_documents`, `expected_evidence`, `expected_access_role`, `expected_behavior`, `difficulty_level`, `category`.
- Không thay đổi nhãn kỳ vọng để làm đẹp điểm số; khi sửa lỗi hệ thống phải giữ nguyên bộ case cũ làm regression baseline.
