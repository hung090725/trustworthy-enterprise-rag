# Định vị Cạnh tranh & Lợi thế Chiến lược (Cuối năm 2026)

Tài liệu này đối chiếu **Trustworthy Enterprise Knowledge AI Platform** với 4 nền tảng mã nguồn mở tự lưu trữ (self-hosted) lớn nhất cuối năm 2026 nhằm xác định chính xác phân khúc chiến thắng và tránh xây dựng trùng lặp dàn trải.

## 1. Bảng Đối chiếu Thực tế (Code-Verified)

| Tiêu chí Chiến lược | Open WebUI | Dify | RAGFlow | AnythingLLM | Trustworthy Enterprise RAG (Dự án này) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Giấy phép SaaS Multi-Tenant** | Cấm gỡ thương hiệu khi >50 user/30 ngày nếu không mua bản Enterprise | Modified Apache 2.0 cấm vận hành dịch vụ Multi-Tenant SaaS nếu không có văn bản cho phép | Apache 2.0 nhưng đòi hỏi hạ tầng khởi điểm nặng (4 CPU, 16 GB RAM, 50 GB đĩa) | Bản Desktop cấm phân phối lại thương mại | **Tự chủ 100% mã nguồn**, thiết kế sẵn Multi-Tenant SaaS + Tenant Quota + Billing |
| **Phân quyền Cấp Tài liệu & DB** | Nhóm người dùng cơ bản | Workspace/App level | Knowledge Base level | Chỉ Workspace level (không phân quyền cấp tài liệu) | **Document-Level RBAC + Department + Classification + PostgreSQL `FORCE RLS` + HNSW `iterative_scan`** (`app/db/repository.py`, `alembic/versions/0006`) |
| **Lọc PII Tiếng Việt (Luật 91/2025)** | Không có sẵn ở bản cộng đồng | Cần tự tích hợp plugin ngoài | Không tích hợp sẵn DLP Việt Nam | Không tích hợp sẵn | **Reversible PII DLP tích hợp sẵn**: CCCD 12 số, SĐT VN (`+84`/0x), MST 10/13 số, STK, thẻ Luhn (`app/core/pii.py`) |
| **Bảo mật MCP (2025–2026)** | MCP HTTP cơ bản | Hỗ trợ gọi công cụ | Hỗ trợ hạn chế | MCP client/server cơ bản | **Zero-Trust MCP Guard**: Bắt buộc Auth, phân tầng `ALLOW/ASK/DENY`, **SHA-256 Pinning chống Rug Pull**, quét **Tool Poisoning**, khóa **Tenant Binding** (`app/mcp/security.py`) |
| **Tối ưu RAG Tiếng Việt** | Tùy thuộc cấu hình ngoài | RRF cơ bản | DeepDoc mạnh nhưng nặng RAM, cần tùy biến thêm VietOCR | Phụ thuộc mô hình ngoài | **Weighted RRF (0.70 Dense / 0.30 Lexical)** + **Cross-Encoder (`BAAI/bge-reranker-v2-m3`)** + **Vision OCR chuyên trị dấu mộc đỏ, hóa đơn nghiêng, bảng biểu VN** (`app/retrieval/`, `app/ingestion/ocr.py`) |
| **Đầu ra Tác vụ & Biểu mẫu** | Chủ yếu Chat | Workflow kéo thả | Chủ yếu tra cứu | Word / PDF / PPTX | **Verified Document Studio** xuất trực tiếp **Word (`.docx`)**, **Excel (`.xlsx`)**, **PowerPoint (`.pptx`)**, **Quiz đào tạo** + **HITL Action Workflows** (`app/studio/`, `app/rag/workflows.py`) |
| **Trải nghiệm Phổ thông & Di động** | Web responsive | Web cho đội sản phẩm | Web kỹ thuật | Có App Desktop & Mobile | **React + shadcn/ui PWA** cài như ứng dụng, **Nói tiếng Việt (`vi-VN`)**, **Chụp ảnh OCR trực tiếp**, thanh điều hướng di động 1 tay (`frontend/`) |

## 2. Ngách Chiến thắng Cốt lõi (Wedge Positioning)

Dự án **không** cạnh tranh bằng cách làm bản sao của ChatGPT wrapper hay kéo-thả no-code như Dify. Giá trị khác biệt nằm ở **3 lớp phòng thủ mà doanh nghiệp Việt Nam bắt buộc phải có khi đưa dữ liệu thật lên AI**:
1. **Kiểm chứng & Không Bịa Đặt (Evidence-First + NLI Verifier)**: Mọi phát biểu quan trọng đều phải khớp nguyên văn bằng chứng và số liệu; thiếu bằng chứng → tự động từ chối (`insufficient_evidence`).
2. **Bảo mật Đa tầng Chuẩn Kiểm toán (Zero-Trust + Luật Dữ liệu Cá nhân 91/2025)**: Từ PostgreSQL `FORCE RLS` + HNSW `iterative_scan`, ẩn danh đảo ngược PII Việt Nam trước khi gửi Cloud LLM, nhật ký kiểm toán nối chuỗi băm (Hash-Chained Audit ISO/IEC 27001 & 42001), đến lá chắn **Zero-Trust MCP** chống Tool Poisoning & Rug Pull.
3. **Vận hành Gọn nhẹ & Khai thác Đa định dạng (DOCX / XLSX / PPTX + PWA Mobile)**: Không cần cụm 16 GB RAM ngay từ ngày đầu nhưng vẫn bóc tách được hóa đơn nghiêng, hợp đồng có dấu mộc đỏ, xuất ngay slide/báo cáo có trích dẫn và cài đặt trực tiếp lên điện thoại qua PWA.
