# Bản đồ Tài liệu Kiến trúc Sống (Living Documentation Index — 5 Trụ cột Chuẩn)

Nhằm tránh phân mảnh tài liệu theo từng giai đoạn phát triển, toàn bộ tài liệu trong `docs/` được quy hoạch thành **5 nhóm chuẩn Enterprise (Architecture, ADR, Compliance & Security, Benchmarks & Evaluation, Runbooks & Playbooks)** với nguồn chân lý duy nhất (Single Source of Truth) cho từng chủ đề.

---

## 1. Architecture (Kiến trúc Hệ thống, Dữ liệu & RAG — Chuẩn C4)
- [SYSTEM_ARCHITECTURE.md](SYSTEM_ARCHITECTURE.md) — Kiến trúc tổng thể Modular Monolith, 2 Trục phục vụ và các ranh giới bảo mật.
- [DATABASE_ARCHITECTURE.md](DATABASE_ARCHITECTURE.md) — Lược đồ PostgreSQL 16 + `pgvector >= 0.8.0` (`halfvec`, `hnsw.iterative_scan`), FORCE RLS và Alembic migrations.
- [RAG_ARCHITECTURE.md](RAG_ARCHITECTURE.md) — Pipeline Hybrid Retrieval (Weighted RRF + Cross-Encoder Reranker) và Evidence-First Citation Verification.
- [API_DOCUMENTATION.md](API_DOCUMENTATION.md) — Danh mục REST API (`/api/v1/*`) và Zero-Trust MCP JSON-RPC (`/api/v1/mcp/rpc`).
- [module_map.md](module_map.md) — Bản đồ 16 phân hệ mã nguồn trong `app/`.

## 2. ADR (Architecture Decision Records & Định vị Sản phẩm)
- [COMPETITIVE_POSITIONING.md](COMPETITIVE_POSITIONING.md) — So sánh chiến lược & lựa chọn công nghệ lõi (pgvector vs vector DB rời, Hybrid RRF, MCP).
- [AI_MODEL_DOCUMENTATION.md](AI_MODEL_DOCUMENTATION.md) — Chiến lược 4-Tier LLM Router (FPT AI Token Factory, Gemini, Offline ODC Ollama `qwen3.5:4b/9b`).
- [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) — Ghi nhận minh bạch các giới hạn hiện tại và Feature Flags cho các phân hệ chưa bật mặc định.

## 3. Compliance & Security (Bảo mật Zero-Trust, ISO/IEC 42001:2023 & iKhiến)
- [../SECURITY.md](../SECURITY.md) — Chính sách bảo mật kho mã, kỷ luật ODC và SLA vá lỗ hổng.
- [SECURITY_AUDIT.md](SECURITY_AUDIT.md) — Báo cáo kiểm toán bảo mật hiện hành (JWT, RBAC/ABAC, FORCE RLS, Proxy DLP, MCP Security).
- [THREAT_MODEL.md](THREAT_MODEL.md) — Mô hình hóa mối đe dọa STRIDE + OWASP LLM Top 10 (Prompt Injection, Tool Poisoning, Rug-Pull, SSRF).
- [FPT_IKHIEN_AND_ISO42001_PROPOSAL.md](FPT_IKHIEN_AND_ISO42001_PROPOSAL.md) — Ánh xạ 4 trụ cột ISO/IEC 42001:2023, FleziPT AI Data/Model Control Gateway và hồ sơ đề xuất thí điểm BU / iKhiến.

## 4. Benchmarks & Evaluation (Đo kiểm Định lượng & ROI)
- [PHASE3_EVALUATION_AND_ROI_REPORT.md](PHASE3_EVALUATION_AND_ROI_REPORT.md) — Kết quả đo kiểm thực tế trên 40 câu hỏi (`Recall@5`, `Groundedness`, `Correct Abstention`, `Red Team`) và so sánh ROI FPT Token Factory vs \$20/seat.
- [AI_EVALUATION_METHODOLOGY.md](AI_EVALUATION_METHODOLOGY.md) — Phương pháp luận 29 chỉ số đánh giá và Automated Red Teaming.
- [FPT_Phase3_Defense_Deck.pptx](FPT_Phase3_Defense_Deck.pptx) — Bộ Slide bảo vệ kỹ thuật & iKhiến xuất tự động từ dữ liệu đo kiểm.

## 5. Runbooks & Playbooks (Triển khai, Vận hành & Demo)
- [FPT_30_60_90_DEMO_PLAYBOOK.md](FPT_30_60_90_DEMO_PLAYBOOK.md) — Kịch bản Live Demo 15 phút, chuyển đổi FPT Token Factory ↔ Offline ODC Ollama và cấu hình IDE MCP (`mcp.json`).
- [FPT_TECHNICAL_DEFENSE_CHECKLIST.md](FPT_TECHNICAL_DEFENSE_CHECKLIST.md) — Checklist kỹ thuật bảo vệ trước Mentor / Tech Lead.
- [DEPLOYMENT_GUIDE.md](DEPLOYMENT_GUIDE.md) & [ENVIRONMENT_SETUP.md](ENVIRONMENT_SETUP.md) — Hướng dẫn triển khai Docker Compose, Lite Mode 1 chạm và cấu hình `.env`.
- [BACKUP_AND_RECOVERY.md](BACKUP_AND_RECOVERY.md) & [TROUBLESHOOTING.md](TROUBLESHOOTING.md) — Quy trình sao lưu, khôi phục (RPO/RTO) và xử lý sự cố vận hành.
