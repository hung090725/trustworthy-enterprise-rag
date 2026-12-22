# Kịch bản 4 Demo Thực chiến Bảo vệ 30 Phút — ODC & BU FPT Software

Tài liệu điều phối buổi bảo vệ **30 phút** trước Hội đồng Kỹ thuật / Mentor / PM tại **FPT Software**. Toàn bộ 4 kịch bản đều có thể chạy kiểm chứng trực tiếp bằng 1 lệnh:
```bash
python scripts/run_4_fpt_demos.py
```

---

## Tổng quan Phân bổ Thời gian (30 Phút)

| Khung giờ | Kịch bản | Đối tượng nhắm tới | Điểm nhấn tạo hiệu ứng thuyết phục |
| :---: | :--- | :--- | :--- |
| **00–07'** | **Demo 1: Trợ lý Hōganshi & Di sản Việt–Anh–Nhật** | Japan ODC (FJP/GDC), BrSE, Dev Legacy | Đọc bảng trộn ô Excel Nhật, phân biệt `Shōsetsu v1.0` hết hiệu lực vs `v2.0`, che My Number (Mod-11), định tuyến FPT Token Factory Tokyo & IDE MCP. |
| **07–14'** | **Demo 2: Live Red-Teaming Zero-Trust & Chặn MCP Rug Pull** | Tech Lead, SecOps, ISO 42001/27001, BU BFSI | Bank A tấn công Bank B -> 0 dòng lọt (FORCE RLS + ACL Cache), phát hiện chữ ẩn HTML, chặn MCP Rug Pull lệch 1 byte SHA-256, xuất ISO 42001 SoA (38 controls) + DPIA Mẫu 10. |
| **14–21'** | **Demo 3: Agentic AMS/SDLC — Text-to-SQL Zero-Lie & Teams HITL** | PM, Delivery Manager, Flezi Foundry | Text-to-SQL 4 lớp (`rag_readonly_user` + `EXPLAIN` + `LIMIT 1000`), đối chiếu GraphRAG Runbook, tạm dừng `interrupt()`, đẩy Adaptive Card Approve/Edit/Reject lên Teams. |
| **21–26'** | **Demo 4: Rút dây mạng Air-Gapped & FinOps FPT Token Factory** | BU Lead, CFO/Delivery Ops, Chính phủ/Ngân hàng | Khóa `AIR_GAPPED` về Local Ollama `qwen3.5:9b` (0 byte thoát ra ngoài), sau đó đo 100 truy vấn FPT Token Factory kết hợp Semantic Cache + Prefix Caching. |
| **26–30'** | **Tổng kết ROI & Hỏi đáp Hội đồng** | Toàn Hội đồng | Đối chiếu [PHASE3_EVALUATION_AND_ROI_REPORT.md](PHASE3_EVALUATION_AND_ROI_REPORT.md) & [FPT_Phase3_Defense_Deck.pptx](FPT_Phase3_Defense_Deck.pptx). |

---

## Quy tắc Dự phòng Sự cố Mạng
- Luôn giữ sẵn bản ghi video màn hình độ phân giải cao cho cả 4 kịch bản trước buổi bảo vệ.
- Nếu mạng hội trường không ổn định, chuyển ngay sang chạy `python scripts/run_4_fpt_demos.py` kết hợp chế độ **Air-Gapped Local Ollama** (`qwen3.5:4b`/`9b`) để chứng minh hệ thống vận hành độc lập 100%.
