# ISO/IEC 42001:2023 Statement of Applicability (38 Controls) & PDPL / APPI Kit

## 1. Ánh xạ Các Nhóm Kiểm soát Cốt lõi Annex A (A.2 – A.10)
Hệ thống hỗ trợ xuất tự động bộ hồ sơ qua `TamperEvidentAuditChain.export_iso42001_soa_and_dpia_form10()` trong `app/core/audit_chain.py`:

| Nhóm Kiểm soát ISO/IEC 42001:2023 | Phạm vi & Mục tiêu | Bằng chứng Kỹ thuật Thực thi |
| :--- | :--- | :--- |
| **A.2 – A.3** (AI Policies & Internal Org) | Phân tách vai trò, quyền hạn và trách nhiệm giải trình | `CODEOWNERS`, `SECURITY.md`, RBAC/ABAC (`app/core/security.py`), `app/core/verticals.py` |
| **A.4** (Resources for AI Systems) | Kiểm soát dữ liệu, hạ tầng, mô hình và nhân lực | `app/ai/fpt_token_factory_client.py`, `deploy/helm/`, `deploy/airgapped/` |
| **A.5** (Assessing Impacts of AI Systems) | Đánh giá tác động quyền riêng tư & rủi ro AI | Bảng `dpia_consent_records` (Migration `0014`), DPIA Mẫu 10, `app/evaluation/red_team.py` |
| **A.6** (AI System Life Cycle — `A.6.2.4`, `A.6.2.6`, `A.6.2.8`) | Vòng đời phát triển, giám sát SLO và ghi log bất biến | `app/evaluation/regression.py`, `app/observability/tracing.py`, `app/core/audit_chain.py` + WORM Anchor |
| **A.7** (Data for AI Systems — `A.7.4`–`A.7.6`) | Nguồn gốc dữ liệu, bản quyền và chất lượng trích xuất | OSPO OCR Guard (`app/ingestion/ocr.py`), OWASP AISVS 8.1.2 Provenance (`app/ingestion/incremental.py`) |
| **A.8** (Information for Interested Parties) | Minh bạch AI và nhãn thông báo EU AI Act Điều 50 | Split-Pane Citation Viewer, `app/static/widget.js` (`EU AI Act Art.50 · RLS`) |
| **A.9** (Use of AI Systems — `A.9.2`, `A.9.4`) | Sử dụng có trách nhiệm & giám sát con người (HITL) | Calibrated Abstention (`app/rag/evidence_first.py`), LangGraph HITL (`app/rag/workflows.py`) |
| **A.10** (Third-Party & Customer Relationships) | Chuỗi cung ứng AI/MCP và ràng buộc đối tác | Verified Internal Registry Cosign+SBOM (`app/mcp/security.py`), Signed Webhooks (`app/ecosystem/`) |

---

## 2. Bộ Hồ sơ Tuân thủ Luật 91/2025/QH15 (PDPL VN), NĐ 356/2025/NĐ-CP & Điều 28 APPI (Nhật Bản)
- **DPIA / CTIA Mẫu 10 (NĐ 356/2025/NĐ-CP)**: Tự động tổng hợp vùng lưu trú dữ liệu (`VN_LAW_91_2025` / `AIR_GAPPED`), cơ chế xóa dữ liệu theo **Điều 14** bằng **Crypto-Shredding** (`app/core/encryption.py`), và bằng chứng lọc PII (`CCCD`, `MST`, `STK`, `SĐT`).
- **Phụ lục Điều 28 APPI (Nhật Bản — ODC)**: Khóa cứng endpoint Tokyo (`JP_ODC` -> `DeepSeek-V4.1-Flash-1214`) hoặc Ollama nội bộ, kết hợp lọc **My Number 12 chữ số (Modulus-11)** trước khi rời hạ tầng ODC.
