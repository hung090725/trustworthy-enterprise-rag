# Architecture Decision Records (ADR-001 → ADR-010)

Theo chuẩn **Michael Nygard** (*Bối cảnh → Phương án đã cân nhắc → Quyết định → Hệ quả & Đánh đổi*).

| Mã | Quyết định Kiến trúc | Phương án bị loại | Lý do & Hệ quả |
| :--- | :--- | :--- | :--- |
| **ADR-001** | **PostgreSQL `pgvector` `halfvec` + Partial Tenant HNSW Index** | Vector DB rời (Pinecone/Qdrant/Milvus) | Giữ nguyên tính nguyên tử ACID với bảng ACL/Audit/RLS; `halfvec` giảm 49.5% RAM; Partial Index + `hnsw.iterative_scan=relaxed_order` trị dứt điểm lỗi RLS Starvation. |
| **ADR-002** | **IBM Docling (MIT) + PaddleOCR-VL-1.6 (Apache-2.0) + ExStruct/VLM** | Marker/Surya (OpenRAIL-M \$5M), MinerU (\$20M/tháng), YomiToku OSS (CC BY-NC-SA) | Sạch 100% bản quyền thương mại cho quy mô Tập đoàn FPT (OSPO compliant), giữ tọa độ BBox và xử lý được Excel Hōganshi Nhật Bản. |
| **ADR-003** | **Bắt buộc `SET LOCAL` (`set_config(..., true)`) + `FORCE RLS` qua PgBouncer Transaction Pooling** | `SET` cấp phiên hoặc lọc `WHERE` ở tầng Python | Ngăn rò rỉ chéo phiên trên kết nối gộp PgBouncer; bảo vệ đa tầng ngay cả khi code Python sót điều kiện lọc. |
| **ADR-004** | **Early-Binding ACL (`acl_principals && ARRAY[...]`) trên GIN Index** | Late-Binding post-filtering | Tránh rò rỉ tồn tại tài liệu (existence leakage) qua độ trễ và tránh cạn ứng viên Top-K ở tenant nhỏ. |
| **ADR-005** | **LightRAG trên PostgreSQL (`WITH RECURSIVE depth<=3` / Apache AGE)** | Microsoft GraphRAG đầy đủ | Chi phí lập chỉ mục và cập nhật gia tăng nhẹ hơn nhiều; kiểm tra lại `tenant_id` & `acl_principals` trên từng bước nhảy. |
| **ADR-006** | **FPT AI Token Factory (VN/Tokyo Residency) + Air-Gapped Ollama (`qwen3.5`)** | Chỉ dùng 1 Cloud API nước ngoài (OpenAI/Anthropic) | Đáp ứng khóa lưu trú dữ liệu Luật 91/2025/QH15 (VN), APPI (Nhật Bản) và chế độ Air-Gapped `$0` API cho ODC tuyệt mật. |
| **ADR-007** | **Cryptographic SHA-256 Descriptor Pinning (`app/mcp/security.py`)** | Tin cậy mô tả tool động từ MCP server | Chặn tấn công Rug Pull & Tool Poisoning ngay khi mô tả/schema/annotations lệch dù 1 byte. |
| **ADR-008** | **Tách nút LangGraph `human_review` & `execute_side_effect` + `If-Match` ETag** | Thực thi side-effect chung trong nút `interrupt()` | Vì LangGraph chạy lại nút bị interrupt từ đầu khi `resume`, tách nút kết hợp `idempotency_key` loại bỏ 100% lỗi chạy đúp. |
| **ADR-009** | **VN CCCD + JP My Number Mod-11 + Secrets DLP & Envelope Encryption Crypto-Shredding** | Chỉ dùng regex đơn giản & khóa dùng chung | Ngăn rò rỉ định danh VN/Nhật trước khi rời mạng nội bộ; hủy KEK giúp xóa vĩnh viễn dữ liệu theo Điều 14 Luật 91/2025. |
| **ADR-010** | **Khóa PR bằng Promptfoo/Garak CI Red-Team Gate (`>= 95%`) + 6 Cổng SLSA L2–3** | Đánh giá thủ công không có ngưỡng chặn | Tự động chặn mọi PR làm tụt độ chính xác RAG, rò rỉ bí mật, hoặc hổng bảo mật CVE Critical/High. |
