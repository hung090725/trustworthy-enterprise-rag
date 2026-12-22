# Hồ sơ Đề xuất Thí điểm Nội bộ BU & Ghi danh Sáng kiến iKhiến

> **Dự án**: Trustworthy Enterprise Knowledge AI Platform (*Nền tảng AI Tri thức Doanh nghiệp Có Kiểm chứng, Bảo mật & Đánh giá Chất lượng*)  
> **Định vị chiến lược**: **AI Data/Model Control Gateway** theo chuẩn **ISO/IEC 42001:2023** & kiến trúc **FleziPT** cho các đơn vị BU / ODC tại **FPT Software**.

---

## 1. Trình bày theo Ngôn ngữ Chiến lược của FPT Software

Thay vì giới thiệu đây là "một ứng dụng chatbot FastAPI + pgvector", giải pháp được thiết kế như **lớp hạ tầng kiểm soát dữ liệu và mô hình AI (AI Data/Model Control Gateway)** giải quyết 3 nỗi đau cốt lõi của các BU/ODC:
1. **Rò rỉ tri thức & bí mật ODC** khi nhân sự dán Spec/Code/Log lên công cụ AI công cộng.
2. **Ảo giác AI (Hallucination)** gây sai sót nghiêm trọng khi đọc đặc tả đa ngôn ngữ (JA/EN/VI), sinh Test Case hoặc tra cứu quy trình vận hành.
3. **Chi phí license cố định (\$20/seat/tháng)** tăng tuyến tính theo quy mô nhân sự, không phù hợp khi triển khai đại trà cho hàng trăm thành viên ODC.

---

## 2. Ánh xạ Kiến trúc vào 4 Trụ cột Quản trị AI chuẩn ISO/IEC 42001:2023 & FleziPT

| Trụ cột Quản trị (ISO/IEC 42001:2023 & FleziPT) | Yêu cầu kiểm soát | Thành phần thực thi trong Mã nguồn | Bằng chứng kiểm chứng |
| :--- | :--- | :--- | :--- |
| **1. Quản trị, Phân quyền & Trách nhiệm giải trình (Governance & Accountability)** | Cô lập hoàn toàn dữ liệu giữa các ODC/Khách hàng; không thể chối bỏ nhật ký truy cập | PostgreSQL 16 **FORCE RLS** (`NOBYPASSRLS`) + RBAC/ABAC (`app/core/security.py`) + **Tamper-Evident Audit Log** nối chuỗi băm SHA-256 (`app/observability/audit_chain.py`) | `0.00%` cross-tenant leakage; `0.00%` unauthorized retrieval trên 40-case benchmark |
| **2. Kiểm soát Dữ liệu Đầu vào/Đầu ra (FleziPT AI Data Control)** | Ngăn dữ liệu nhạy cảm rời khỏi vùng tin cậy; tự động che PII và bí mật kỹ thuật | **Proxy DLP & Reversible Tokenization** (`app/core/pii.py`) che API Key (`sk-`, `AIza`, `ghp_`, `fpt_`, `rag_live_`), mã dự án (`ODC-`, `PRJ-`), CCCD 12 số, SĐT VN, MST, STK, thẻ Luhn; tuân thủ Luật 91/2025/QH15 | Unit test `test_pii_masks_and_tokenizes_api_keys_and_odc_project_codes` PASS |
| **3. Kiểm soát Mô hình & Tối ưu Chi phí (FleziPT AI Model Control)** | Chuyển đổi linh hoạt giữa Cloud nội bộ và Offline air-gapped; không khóa cứng 1 nhà cung cấp | **4-Tier LLM Router** (`app/ai/llm_router.py`) + **FPT AI Token Factory preset** (`create_fpt_token_factory_client` + `/rerank`) + **Offline ODC Ollama** (`qwen3.5:4b/9b`) + **Semantic Cache** | Tiết kiệm **>97% chi phí** cho BU 100 người so với \$20/seat; \$0 API ở chế độ Offline ODC |
| **4. Minh bạch, Kiểm chứng & An toàn Agent (Transparency & AI Risk Control)** | Mọi phát biểu phải có trích dẫn nguyên văn; chống Prompt Injection & tấn công MCP Tool | **Evidence-First Verifier** (`app/rag/evidence_first.py`) + **Split-View Citation Inspector** + **Zero-Trust MCP Gateway** (`app/mcp/security.py`: Allow/Ask/Deny, SHA-256 Rug-Pull Pinning, SSRF Guard) | Groundedness **100.0%**, Correct Abstention **87.5%**, Red Team chặn **7/7 (100%)**, Prompt Injection lọt **0.0%** |

---

## 3. Tóm tắt Số liệu Đo kiểm Thực tế & ROI (Cơ sở Chấm điểm iKhiến)

Toàn bộ số liệu được đo lặp lại tự động bằng lệnh `python scripts/run_phase3_benchmark_and_deck.py` (chi tiết tại [PHASE3_EVALUATION_AND_ROI_REPORT.md](PHASE3_EVALUATION_AND_ROI_REPORT.md)):

- **Chất lượng Truy xuất (40 câu hỏi thực tế)**: **Recall@5 = 100.00%**, **MRR = 1.0000**.
- **Độ tin cậy câu trả lời**: **Groundedness / Faithfulness = 100.00%**, **Correct Abstention Rate = 87.50%**, **False Abstention Rate = 0.00%**.
- **An toàn & Chống tấn công**: **0.00%** Prompt Injection lọt qua, **0.00%** truy xuất trái phép tài liệu Confidential/Restricted, **0.00%** rò rỉ chéo tenant, **7/7** kịch bản Automated Red Team bị chặn.
- **Hiệu quả Tài chính (ROI) trên FPT AI Token Factory** (đo thực tế `821.5 tokens/truy vấn`, 120 truy vấn/người/tháng, Semantic Cache 35%):
  - **Nhóm 20 nhân sự**: ~\$46/tháng thay vì \$400/tháng (**tiết kiệm ~88.5%**).
  - **BU 100 nhân sự**: ~\$48/tháng thay vì \$2,000/tháng (**tiết kiệm ~97.6%**, ~\$23,400/năm).
  - **Trung tâm 500 nhân sự**: ~\$134/tháng thay vì \$10,000/tháng (**tiết kiệm ~98.7%**, ~\$118,000/năm).

---

## 4. Lộ trình Đề xuất Thí điểm Nội bộ BU (4 Tuần) & Kỷ luật ODC

1. **Tuần 1 — Phê duyệt Phạm vi & Hạ tầng Nội bộ**:
   - Xin phê duyệt bằng văn bản của PM/BUL và InfoSec để dựng 1 instance Docker Compose nội bộ (`pgvector/pgvector:0.8.0-pg16`, kết nối FPT Token Factory hoặc Offline Ollama).
   - **Nguyên tắc đỏ ODC**: Chỉ nạp tài liệu quy trình nội bộ BU hoặc Spec tổng hợp đã được phê duyệt; tuyệt đối không nạp tài liệu gốc của khách hàng ODC khi chưa có văn bản cho phép.
2. **Tuần 2 — Pilot Nhóm Dev / QA / BrSE (5–15 thành viên)**:
   - Áp dụng **Trục A1 (Spec-to-TestCase & Impact Analysis)** và xuất **Jira CSV** trên đặc tả đa ngôn ngữ JA/EN/VI.
   - Ghi nhận thời gian tiết kiệm thực tế (giờ công/sprint) qua `audit_logs` và khảo sát nhóm thí điểm.
3. **Tuần 3 — Cắm Zero-Trust MCP Gateway vào IDE (VS Code / Cursor)**:
   - Cho lập trình viên tra cứu Runbook, Coding Convention và kiến trúc hệ thống cũ ngay trong IDE mà vẫn đi qua **FORCE RLS + Proxy DLP**.
4. **Tuần 4 — Nghiệm thu Pilot & Nộp Hồ sơ Sáng kiến iKhiến**:
   - Đóng gói báo cáo giờ công tiết kiệm + ROI thực tế + [FPT_Phase3_Defense_Deck.pptx](FPT_Phase3_Defense_Deck.pptx) để bảo vệ cuối kỳ OJT/thử việc và ghi danh sáng kiến **iKhiến** cấp BU/Đơn vị.

---

## 5. Minh chứng Năng lực AI-Augmented Engineer / AI Champion

- **Tư duy Hệ thống & Kiểm chứng (Beyond Coding)**: Không dừng ở việc gọi API LLM; tự xây dựng pipeline đánh giá định lượng 29 chỉ số, bộ Red Team tự động và 293+ bài test hồi quy chạy tự động.
- **Kỷ luật Bảo mật Doanh nghiệp**: Chủ động cô lập tính năng chưa chín bằng Feature Flag, tách sạch kho mã sản xuất (`741 KB`), và tuân thủ tuyệt đối nguyên tắc không rò rỉ dữ liệu khách hàng ODC.
- **Tạo giá trị Đo đạc được**: Sẵn sàng đưa công cụ vào vận hành thí điểm giúp đội nhóm tăng tốc đọc Spec, sinh Test Case và tra cứu quy trình với chi phí chỉ bằng **<3%** gói SaaS thương mại.
