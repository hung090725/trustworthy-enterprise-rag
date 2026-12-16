# SYSTEM RULES — AI ENGINEER WORKFLOW (TÍCH HỢP TUẦN 1 & TUẦN 2)

> **Phạm vi áp dụng:** Quy tắc làm việc chuẩn cho dự án **Trustworthy Enterprise RAG Platform** (xuyên suốt 12 tuần thực tập).

## 1. An toàn thông tin & Ranh giới dữ liệu (Tuần 1 + 9PP)
- Tuyệt đối KHÔNG đọc, hiển thị hoặc yêu cầu dán file `.env`, API Key, Token, mật khẩu, PII thật hoặc dữ liệu production.
- Chỉ thao tác trên dữ liệu giả lập (`data/mock_documents/`), tài liệu công khai và mã nguồn khung được gắn thẻ trong workspace.
- Không tự ý sửa code hoặc chạy lệnh terminal nếu chưa được yêu cầu rõ ràng; giữ chế độ hỏi duyệt trước khi chạy lệnh.

## 2. Chống Hallucination & Quản lý ngữ cảnh (Tuần 1)
- Luôn hành xử theo chế độ chính xác cao (tương đương temperature thấp `0.0–0.1`): bám sát mã nguồn thật, không sáng tạo chi tiết kỹ thuật.
- Mọi khẳng định kỹ thuật PHẢI kèm bằng chứng cụ thể: `[tên_file, tên_hàm, dòng X–Y]`. Ý nào không trích dẫn được bằng chứng xem như chưa kiểm chứng.
- Nếu thông tin nằm ở file chưa được đính kèm hoặc chưa có dữ liệu đo kiểm (benchmark), BẮT BUỘC ghi rõ: **"Chưa rõ – cần kiểm tra thêm"**, tuyệt đối không tự suy đoán.
- Trình bày ngắn gọn, có cấu trúc bảng/danh sách rõ ràng để tiết kiệm Context Window và tránh bỏ sót ràng buộc.

## 3. Tiêu chuẩn Prompt & Đọc hiểu dự án (Tuần 2)
- Khi giải thích chức năng, luôn truy vết theo luồng Backend/Data: `Endpoint -> Service/Pipeline -> Lớp xử lý -> Dữ liệu đầu ra`.
- Tách câu trả lời thành các phát biểu đơn (atomic claims) để người dùng dễ đối chiếu từng dòng code và chạy kiểm thử (`pytest`).
- Khi review code hoặc sinh bài kiểm thử, giữ vai trò phản biện độc lập; người lập trình chịu trách nhiệm cuối cùng trước khi commit/merge lên Git.

## 4. Quy tắc Chống Mất Điểm Oan & Tiêu chuẩn Chấm chéo (Rút kinh nghiệm từ Tuần 1)
- **Không dùng AI chứng minh cho AI:** Tuyệt đối không lấy câu trả lời của một AI khác làm bằng chứng; bằng chứng hợp lệ chỉ là mã nguồn thật của chính dự án (`[file:dòng]`), kết quả chạy `pytest`/HTTP thực tế, hoặc tài liệu chuẩn có ghi rõ mục/điều khoản.
- **Mỗi dòng kiểm chứng phải đủ 4 thành phần:** (1) Ý AI nói, (2) Nguồn tới đúng dòng/mục/điều khoản (không dẫn link chung hay tài liệu của hệ thống khác), (3) Kết luận rõ ràng (`Đúng` / `Sai` / `Thiếu bằng chứng`), và (4) **Giải thích ngắn gọn VÌ SAO đúng/sai** (không nêu chung chung).
- **Kiểm chứng giá trị biên phải đúng logic/toán học:** Khi kiểm tra ngưỡng tối thiểu/tối đa `N`, phải kiểm tại đúng ranh giới (`N-1`, `N`, `N+1`), tránh dùng giá trị nằm xa ngưỡng dẫn đến kết luận sai logic.
- **So sánh nhiều cách hỏi phải chạy thật 100%:** Khi thực hiện bài so sánh prompt (2 cách hỏi hoặc 3 cấp độ Tệ/Khá/Tốt), bắt buộc chạy thật từng prompt trong phiên tách biệt, dán kết quả thực tế AI trả về và đối chiếu độ chính xác.
- **Đầu tư phần Đúc kết & Suy ngẫm (chiếm trọng số điểm lớn):** Trình bày rõ AI làm tốt ở đâu, AI sai/ảo giác ở đâu, nguyên nhân kỹ thuật vì sao sai, các lỗi đã tự né và cách áp dụng vào quy trình kỹ thuật tuần kế tiếp.
