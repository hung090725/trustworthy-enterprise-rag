# FPT Software 30–60–90 Day Technical Defense & Live Demo Playbook

Tài liệu vận hành ngắn gọn phục vụ buổi **Live Demo trước Mentor / PM / Tech Lead tại FPT Software** và chuẩn hóa chuyển đổi giữa **FPT AI Token Factory** và **Offline ODC (Ollama)**.

---

## 1. Quy tắc An toàn Dữ liệu ODC (Bắt buộc — Zero Exception)

1. **Tuyệt đối KHÔNG nạp tài liệu thật của khách hàng ODC** (source code, spec thật, hóa đơn, hợp đồng, log production) vào bản demo hoặc bất kỳ Cloud LLM nào khi **chưa có văn bản phê duyệt chính thức của PM và Information Security (InfoSec)**.
2. Mọi buổi demo công khai hoặc báo cáo OJT/thử việc chỉ sử dụng:
   - Bộ 10 tài liệu doanh nghiệp tổng hợp sẵn trong `data/mock_documents/`.
   - Các đặc tả kỹ thuật tổng hợp đa ngôn ngữ (JA / EN / VI) tự tạo trong tab **FPT Suite**.
3. Khi chạy trên hạ tầng nhạy cảm, luôn bật **Proxy DLP (`app/core/pii.py`)**: tự động che và mã hóa đảo ngược **API Key** (`sk-...`, `AIza...`, `ghp_...`, `fpt_...`, `rag_live_...`), **Mã dự án ODC** (`ODC-...`, `PRJ-...`), **CCCD 12 số**, **SĐT Việt Nam**, **MST**, **STK ngân hàng**, và **số thẻ thanh toán chuẩn Luhn**.

---

## 2. Chuyển đổi nhanh Provider: FPT Token Factory ↔ Offline ODC (Ollama)

### Phương án A — FPT AI Token Factory (OpenAI-compatible Cloud/Internal Gateway)
Cấu hình trong `.env` (không commit `.env` lên Git):
```env
AI_PROVIDER=openai_compatible
EMBEDDING_DIMENSION=768
OPENAI_COMPAT_BASE_URL=https://mkp-api.fptcloud.com/v1
OPENAI_COMPAT_API_KEY=<FPT_TOKEN_FACTORY_API_KEY>
OPENAI_COMPAT_LLM_MODEL=DeepSeek-R1
OPENAI_COMPAT_EMBEDDING_MODEL=Vietnamese_Embedding
RERANKER_PROVIDER=auto
RERANKER_ENDPOINT_URL=https://mkp-api.fptcloud.com/v1/rerank
RERANKER_MODEL=BAAI/bge-reranker-v2-m3
```
Trong Python có thể khởi tạo trực tiếp qua `create_fpt_token_factory_client()` trong `app/ai/openai_compatible_client.py` (hỗ trợ đầy đủ `embed()`, `generate()`, và `rerank()`).

### Phương án B — Offline ODC / Air-Gapped (100% cục bộ bằng Ollama)
Không có gói tin nào rời khỏi máy trạm / mạng nội bộ ODC:
```env
AI_PROVIDER=ollama
EMBEDDING_DIMENSION=768
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
OLLAMA_LLM_MODEL=qwen3.5:4b   # Laptop 8GB RAM; dùng qwen3.5:9b cho máy 16GB RAM
```
Hoặc chạy 1 chạm bằng `scripts/start_lite_mode.ps1` (Windows) / `scripts/start_lite_mode.sh` (Linux/macOS).

---

## 3. Cắm trực tiếp vào VS Code / Cursor qua Zero-Trust MCP Gateway

Lấy cấu hình tự động từ API `GET /api/v1/solutions/fpt/ide-mcp-config` (hoặc tab **FPT Suite → A3 IDE MCP Gateway**), lưu vào `.vscode/mcp.json` hoặc `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "trustworthy-enterprise-rag": {
      "url": "http://127.0.0.1:8000/api/v1/mcp/rpc",
      "headers": {
        "Authorization": "Bearer ${env:RAG_JWT_TOKEN}",
        "X-Tenant-Id": "fpt-odc-demo"
      }
    }
  }
}
```

Các lớp bảo vệ MCP đang chạy thực tế (`app/mcp/security.py`):
- **Allow / Ask / Deny** theo độ rủi ro của tool (`draft_verified_action` bắt buộc HITL `pending_approval`).
- **SHA-256 Rug-Pull Pinning** phát hiện thay đổi ngầm định nghĩa tool.
- **Tool Poisoning Scanner** chặn `<IMPORTANT>`, silent BCC, và chuỗi Base64 che giấu lệnh.
- **No-Token-Passthrough + Egress Allowlist + SSRF IP Guard**.

---

## 4. Kịch bản Live Demo 15 phút trước Mentor / Tech Lead

1. **Phút 0–3 — Kiến trúc & Bảo mật Đa tầng**:
   - Mở `GET /health` và tab **Bảo mật & LLMOps**; trình bày **FORCE RLS** trên PostgreSQL + `pgvector >= 0.8.0` (`hnsw.iterative_scan = relaxed_order`, `halfvec(768)`).
   - Chạy thử 1 truy vấn có chứa `ODC-JP-BANK-01`, `sk-...`, CCCD để chứng minh **Proxy DLP** che hoàn toàn trước khi gọi LLM.
2. **Phút 3–7 — Trục A (FPT Software Enterprise Suite)**:
   - Mở tab **FPT Suite → A1 Spec-to-TestCase**: nhập đặc tả JA/EN/VI, đối chiếu bản Spec cũ/mới (Impact Analysis) và xuất ngay tệp **Jira CSV** hoặc **Excel Test Case**.
   - Mở **A2 Legacy ODC Companion**: cho thấy cách cô lập ODC và sinh báo cáo tuân thủ **ISO 27001 / ISO 42001 / CMMI L5**.
3. **Phút 7–11 — Evidence-First RAG & Split-View Citation Inspector**:
   - Đặt câu hỏi về chính sách nghỉ phép / SLA P1 → bấm vào từng trích dẫn để mở **Split-View Citation Inspector** đối chiếu nguyên văn.
   - Thử câu hỏi ngoài tài liệu để chứng minh cơ chế **Abstention (từ chối trả lời khi thiếu bằng chứng)** và thử câu lệnh **Prompt Injection** để chứng minh Guardrail chặn sạch.
4. **Phút 11–15 — Đo lường Định lượng & Trục B**:
   - Mở **Evaluation Dashboard** + kết quả `python -m pytest -q` (100% pass, không mock kết quả ảo).
   - Giới thiệu nhanh cấu hình ngành dọc (`GET /api/v1/solutions/verticals`: 5 ngành FPT Software + 3 gói cộng đồng Việt Nam dùng chung 1 lõi).
