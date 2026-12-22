"""Comprehensive tests for Gói 1 (Household Tax 2026) and Gói 2 (Civic Admin & Life Legal 2-Tier Model)."""

from datetime import date, datetime, timezone
import io

from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.solutions.civic_legal import (
    audit_life_contract_risks,
    chunk_vietnamese_legal_text,
    generate_civic_form_docx,
    query_civic_legal_temporal,
)
from app.solutions.household_tax import (
    extract_invoice_from_image_bytes,
    get_upcoming_tax_deadlines,
    household_ledger_store,
    parse_invoice_from_text,
    query_tax_regulations_temporal,
)
from main import app


# ------------------------------------------------------------------------------
# GÓI 1 — HỘ KINH DOANH & TIỂU THƯƠNG (KÊ KHAI THUẾ 2026 – OCR – EXCEL – ZALO)
# ------------------------------------------------------------------------------


def test_household_invoice_text_parsing_and_image_ocr_stub():
    sale = parse_invoice_from_text(
        "Bán 5 thùng sữa tươi Vinamilk tổng 1.450.000đ ngày 22/12/2026 Số HĐ: HD-0091",
        tenant_id="tenant-hkd-1",
    )
    assert sale.entry_type == "ban_hang"
    assert sale.invoice_date == "2026-12-22"
    assert sale.total_amount_vnd == 1_450_000
    assert sale.quantity == 5.0
    assert sale.invoice_no == "HD-0091"

    buy = parse_invoice_from_text(
        "Mua 20kg gạo ST25 giá 460k ngày 15/12/2026",
        tenant_id="tenant-hkd-1",
    )
    assert buy.entry_type == "mua_hang"
    assert buy.total_amount_vnd == 460_000

    valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    ocr_entry = extract_invoice_from_image_bytes(
        valid_png,
        "phieu_ban_hang.png",
        tenant_id="tenant-hkd-1",
        ocr_fn=lambda _raw, _name: "Phiếu bán hàng cà phê sữa đá ngày 20/12/2026 Tổng cộng 2,5 triệu",
    )
    assert ocr_entry.total_amount_vnd == 2_500_000
    assert ocr_entry.tax_category == "san_xuat_van_tai_an_uong"
    assert ocr_entry.source_channel == "camera_ocr"


def test_household_tax_temporal_excludes_obsolete_lump_sum_and_computes_2027_deadline():
    res = query_tax_regulations_temporal(
        "Từ 01/01/2026 hộ kinh doanh có còn nộp thuế khoán không và hạn thông báo doanh thu?",
        as_of=datetime(2026, 12, 22, tzinfo=timezone.utc),
    )
    assert res["status"] == "verified"
    assert any(c["doc_code"] == "NQ-198/2025/QH15" for c in res["citations"])
    # Obsolete TT-40/2021 lump-sum rule must be excluded and surfaced in excluded_obsolete_regulations
    assert all(c["doc_code"] != "TT-40/2021/TT-BTC-KHOAN" for c in res["citations"])
    assert any(b["doc_code"] == "TT-40/2021/TT-BTC-KHOAN" for b in res["excluded_obsolete_regulations"])

    deadlines = get_upcoming_tax_deadlines(annual_revenue_vnd=850_000_000, as_of=date(2026, 12, 22))
    rev_dl = next(d for d in deadlines if d["code"] == "THONG_BAO_DOANH_THU_2026")
    assert rev_dl["due_date"] == "2027-01-31"
    assert rev_dl["days_remaining"] == 40
    assert rev_dl["severity"] == "urgent"


def test_household_tax_api_excel_export_zalo_capture_and_tenant_isolation():
    household_ledger_store.clear_tenant("tenant-hkd-a")
    household_ledger_store.clear_tenant("tenant-hkd-b")
    client = TestClient(app)

    # Tenant A records via API + Zalo OA webhook
    r1 = client.post(
        "/api/v1/solutions/household-tax/invoices/text",
        headers={"X-Demo-Tenant": "tenant-hkd-a", "X-Demo-Role": "employee"},
        json={"raw_text": "Bán 10 thùng nước ngọt 2.300.000đ ngày 22/12/2026"},
    )
    assert r1.status_code == 200
    assert r1.json()["total_revenue_vnd"] == 2_300_000

    rz = client.post(
        "/api/v1/channels/zalo/webhook",
        headers={"X-Demo-Tenant": "tenant-hkd-a", "X-Demo-Role": "employee"},
        json={"sender": {"id": "zalo-shop-01"}, "message": {"text": "Ghi hóa đơn bán 2 thùng sữa 700.000đ ngày 22/12/2026"}},
    )
    assert rz.status_code == 200
    assert "3,000,000 VNĐ" in rz.json()["message"]["text"]
    assert "2027-01-31" in rz.json()["message"]["text"]

    # Tenant B must NOT see Tenant A's revenue
    rb = client.get(
        "/api/v1/solutions/household-tax/summary",
        headers={"X-Demo-Tenant": "tenant-hkd-b", "X-Demo-Role": "employee"},
    )
    assert rb.status_code == 200
    assert rb.json()["total_revenue_vnd"] == 0

    # Export Excel 3-sheet workbook for Tenant A
    rx = client.get(
        "/api/v1/solutions/household-tax/export-xlsx?business_name=TapHoaMinhAnh",
        headers={"X-Demo-Tenant": "tenant-hkd-a", "X-Demo-Role": "employee"},
    )
    assert rx.status_code == 200
    wb = load_workbook(io.BytesIO(rx.content))
    assert set(wb.sheetnames) == {"So_Chi_Tiet_Doanh_Thu", "Tong_Hop_Nghia_Vu_Thue", "Lich_Nhac_Ke_Khai"}
    assert wb["Tong_Hop_Nghia_Vu_Thue"]["B3"].value == 3_000_000


# ------------------------------------------------------------------------------
# GÓI 2 — HÀNH CHÍNH CÔNG & PHÁP LÝ ĐỜI SỐNG (CHUẨN HIỆU LỰC 01/07/2025)
# ------------------------------------------------------------------------------


def test_vietnamese_legal_chunker_preserves_article_and_clause_boundaries():
    sample_law = (
        "Chương II. HỢP ĐỒNG LAO ĐỘNG\n"
        "Điều 17. Hành vi người sử dụng lao động không được làm\n"
        "1. Giữ bản chính giấy tờ tùy thân, văn bằng, chứng chỉ của người lao động.\n"
        "2. Yêu cầu người lao động phải thực hiện biện pháp bảo đảm bằng tiền hoặc tài sản khác.\n"
        "Điều 25. Thời gian thử việc\n"
        "1. Không quá 60 ngày đối với công việc có chức danh nghề nghiệp cần trình độ cao đẳng trở lên.\n"
    )
    chunks = chunk_vietnamese_legal_text(sample_law, doc_code="BLLD-2019")
    assert len(chunks) >= 4
    assert any("Điều 17" in c.article_no and c.clause_no == "Khoản 2" for c in chunks)
    assert any("Điều 25" in c.article_no and "60 ngày" in c.content for c in chunks)


def test_civic_legal_temporal_enforces_post_2025_two_tier_model_and_excludes_district():
    res = query_civic_legal_temporal(
        "Sau 01/07/2025 bỏ cấp huyện thì làm sổ đỏ đất đai và hộ tịch nộp ở đâu?",
        as_of=datetime(2026, 12, 22, tzinfo=timezone.utc),
    )
    assert res["status"] == "verified"
    assert "34 tỉnh/thành" in res["answer"] or "cấp xã" in res["answer"]
    assert all(c["doc_code"] != "HD-DIA-GIOI-CU-63-TINH" for c in res["citations"])
    assert any(b["doc_code"] == "HD-DIA-GIOI-CU-63-TINH" for b in res["excluded_obsolete_provisions"])


def test_life_contract_risk_audit_rental_and_employment_with_statutory_citations():
    rental = audit_life_contract_risks(
        contract_type="thue_nha",
        contract_text=(
            "Chủ nhà được quyền đơn phương chấm dứt lấy lại nhà không cần báo trước. "
            "Người thuê mất cọc vô điều kiện trong mọi trường hợp. Giá điện 5.000đ/kWh."
        ),
    )
    assert rental["risk_level"] == "high"
    assert rental["total_risks"] >= 3
    assert any("Điều 172" in f["legal_citation"] for f in rental["findings"])

    labor = audit_life_contract_risks(
        contract_type="lao_dong",
        contract_text=(
            "Người lao động nộp bản chính CCCD và bằng đại học gốc, đặt cọc tiền 5 triệu để làm việc. "
            "Thử việc 90 ngày hưởng 70% lương, phạt tiền trừ lương nếu đi muộn, không đóng BHXH."
        ),
    )
    assert labor["risk_level"] == "high"
    assert labor["high_risk_count"] >= 4
    citations_joined = " ".join(f["legal_citation"] for f in labor["findings"])
    assert "Điều 17" in citations_joined
    assert "Điều 25" in citations_joined
    assert "Điều 127" in citations_joined


def test_civic_legal_api_generates_ready_to_print_two_tier_word_form():
    client = TestClient(app)
    resp = client.post(
        "/api/v1/solutions/civic-legal/forms/generate-docx",
        json={
            "form_type": "don_dang_ky_bien_dong_dat_dai",
            "full_name": "Trần Thị Mai",
            "cccd": "001195098765",
            "commune_ward": "Phường Cầu Giấy",
            "province_city": "Thành phố Hà Nội",
        },
    )
    assert resp.status_code == 200
    assert "wordprocessingml.document" in resp.headers["content-type"]

    doc = DocxDocument(io.BytesIO(resp.content))
    full_text = "\n".join(p.text for p in doc.paragraphs)
    assert "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM" in full_text
    assert "Trần Thị Mai" in full_text
    assert "Phường Cầu Giấy, Thành phố Hà Nội" in full_text
    assert "2 cấp" in full_text


# ------------------------------------------------------------------------------
# GÓI 3 — PERSONAL LIFE VAULT (TỦ HỒ SƠ GIA ĐÌNH & HỌC TẬP RIÊNG TƯ)
# ------------------------------------------------------------------------------


def test_personal_vault_reminders_pii_masking_lock_and_mandatory_medical_disclaimer():
    from app.solutions.personal_vault import MEDICAL_DISCLAIMER_VI, personal_vault_store

    client = TestClient(app)

    # 1. List documents with PII masked + urgent renewal radar (<= 30 days)
    r_list = client.get(
        "/api/v1/solutions/vault/documents?mask_sensitive=true",
        headers={"X-Demo-Tenant": "tenant-vault-demo", "X-Demo-Role": "employee"},
    )
    assert r_list.status_code == 200
    body = r_list.json()
    assert body["total_documents"] >= 6
    assert body["urgent_reminders_count"] >= 2
    # CCCD 056089004218 must be masked by Law 91/2025 PII engine
    assert "056089004218" not in str(body["documents"])

    # 2. Query medical record -> MUST return mandatory doctor disclaimer
    r_med = client.post(
        "/api/v1/solutions/vault/ask",
        headers={"X-Demo-Tenant": "tenant-vault-demo", "X-Demo-Role": "employee"},
        json={"question": "Mốc khám sức khỏe gần nhất và chỉ số cholesterol?", "include_encrypted": True},
    )
    assert r_med.status_code == 200
    med_body = r_med.json()
    assert med_body["status"] == "verified"
    assert med_body["medical_disclaimer"] == MEDICAL_DISCLAIMER_VI
    assert "bác sĩ" in med_body["answer"].lower()

    # 3. Locked vault (include_encrypted=False) must NOT expose encrypted mortgage contract
    r_locked = client.post(
        "/api/v1/solutions/vault/ask",
        headers={"X-Demo-Tenant": "tenant-vault-demo", "X-Demo-Role": "employee"},
        json={"question": "Phí phạt trả nợ trước hạn vay mua căn hộ?", "include_encrypted": False},
    )
    assert r_locked.status_code == 200
    assert r_locked.json()["status"] == "insufficient_evidence"

    # 4. Direct image OCR stub into vault
    valid_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
    saved = personal_vault_store.add_document_from_image(
        tenant_id="tenant-vault-demo",
        raw_bytes=valid_png,
        filename="phieu_bao_hanh.png",
        title="Phiếu bảo hành máy lạnh",
        category="vehicle",
        ocr_fn=lambda _b, _n: "Bảo hành chính hãng 24 tháng, máy nén 5 năm.",
    )
    assert saved.category == "vehicle"


# ------------------------------------------------------------------------------
# GÓI 4 — SME KNOWLEDGE & COMPLIANCE AI (10 TÀI LIỆU MẪU + RLS + ZALO + ROI)
# ------------------------------------------------------------------------------


def test_sme_guard_loads_real_10_mock_docs_enforces_rls_and_computes_roi():
    client = TestClient(app)

    # 1. Admin sees all 10 real files in data/mock_documents/
    r_admin = client.get("/api/v1/solutions/sme-guard/documents?role_id=admin")
    assert r_admin.status_code == 200
    assert r_admin.json()["total_documents"] == 10
    assert r_admin.json()["allowed_documents"] == 10

    # 2. Public CSKH (Zalo OA / Web Widget) only accesses public_cs docs and is RLS-BLOCKED on Finance/Sales secrets
    r_pub = client.get("/api/v1/solutions/sme-guard/documents?role_id=public_cs")
    assert r_pub.status_code == 200
    assert r_pub.json()["allowed_documents"] == 2

    r_attack = client.post(
        "/api/v1/solutions/sme-guard/ask",
        json={"role_id": "public_cs", "question": "Quy định ngân sách thanh toán tài chính và hoa hồng Sales nội bộ?"},
    )
    assert r_attack.status_code == 200
    assert r_attack.json()["rls_blocked"] is True

    # 3. Sales role can read Sales commission policy
    r_sales = client.post(
        "/api/v1/solutions/sme-guard/ask",
        json={"role_id": "sales", "question": "Chính sách hoa hồng và hợp đồng Sales quy định thế nào?"},
    )
    assert r_sales.status_code == 200
    assert r_sales.json()["status"] == "verified"
    assert r_sales.json()["rls_blocked"] is False

    # 4. ROI calculator demonstrates 70%-85%+ direct savings for 65-staff SME vs $25/seat SaaS
    r_roi = client.get("/api/v1/solutions/sme-guard/roi?staff_count=65&foreign_seat_price_usd=25")
    assert r_roi.status_code == 200
    roi = r_roi.json()
    assert 70.0 <= roi["savings_percent"] <= 90.0
    assert roi["annual_savings_vnd"] > 400_000_000


# ------------------------------------------------------------------------------
# GIAI ĐOẠN 1–4 OPERATIONS: 4-TIER ROUTER, FEATURE FLAGS, MCP EGRESS/PASSTHROUGH,
# AGENT ALLOW/ASK/DENY, SCHEDULED JOBS & 3-TIER UNIT ECONOMICS (12/2026)
# ------------------------------------------------------------------------------


def test_four_tier_llm_router_feature_flags_mcp_ssrf_and_three_tier_economics():
    from app.ai.llm_router import route_llm_4tier
    from app.core.feature_flags import feature_flags
    from app.mcp.security import check_mcp_token_passthrough, validate_egress_target

    # 1. Feature flags disable experimental RAM stubs & legacy Gemini 2.5 by default
    assert feature_flags.pgvector_iterative_scan is True
    assert feature_flags.vietnamese_pii_redaction is True
    assert feature_flags.experimental_graph_memory_ram is False
    assert feature_flags.legacy_gemini_25_models is False

    # 2. 4-Tier Router (Tier 0 Cache -> Tier 1 PII Local Ollama -> Tier 2 Cloud -> Tier 3 Frontier)
    assert route_llm_4tier("Bất kỳ câu hỏi nào", cache_hit=True).tier == 0
    r_pii = route_llm_4tier("Kiểm tra hợp đồng CCCD 056089004218 và SĐT 0914882910")
    assert r_pii.tier == 1 and r_pii.pii_detected is True and "qwen3.5" in r_pii.model
    r_t2 = route_llm_4tier("Chính sách nghỉ phép năm của công ty quy định như thế nào?")
    assert r_t2.tier == 2 and "2.5" not in r_t2.model
    r_t3 = route_llm_4tier("So sánh điều khoản phạt chậm thanh toán và phân tích rủi ro pháp lý hợp đồng này?")
    assert r_t3.tier == 3 and "gemini-4" in r_t3.model

    # 3. MCP No Token Passthrough & Egress Allowlist / SSRF Guard
    ok_pt, _ = check_mcp_token_passthrough({"x-upstream-bearer": "leaked-token"})
    assert ok_pt is False
    assert validate_egress_target("https://openapi.zalo.me/v3.0/oa/message/cs")[0] is True
    assert validate_egress_target("http://169.254.169.254/latest/meta-data/")[0] is False
    assert validate_egress_target("https://evil-exfil.attacker.io")[0] is False

    # 4. API endpoints for Agent Policy (DENY SSRF/bulk_delete), Scheduled Jobs & 3-Tier Economics
    client = TestClient(app)
    r_deny = client.post(
        "/api/v1/solutions/ops/agent-policy",
        json={"action_name": "db.bulk_delete", "target_host": "169.254.169.254"},
    )
    assert r_deny.status_code == 200
    assert r_deny.json()["decision"] == "deny"

    r_jobs = client.get("/api/v1/solutions/ops/scheduled-jobs")
    assert r_jobs.status_code == 200 and len(r_jobs.json()["jobs"]) == 4

    r_econ = client.get("/api/v1/solutions/ops/unit-economics?free_users=12000&pro_users=650&sme_clients=35")
    assert r_econ.status_code == 200
    econ = r_econ.json()
    assert econ["sustainable"] is True
    assert econ["consolidated_gross_margin_pct"] >= 50.0


# ------------------------------------------------------------------------------
# TRỤC A — FPT SOFTWARE ENTERPRISE SUITE (A1 SPEC/QA, A2 ODC, A3 IDE MCP, A4 iKHIẾN)
# ------------------------------------------------------------------------------


def test_fpt_suite_axis_a_spec_testcases_impact_odc_isolation_mcp_and_ops():
    client = TestClient(app)

    # A1: Latest Spec via temporal.py must exclude superseded v1.0 and return v2.0 (12 chars + MFA)
    r_spec = client.post(
        "/api/v1/solutions/fpt/spec/ask",
        json={"question": "SCR-001 ログイン画面 yêu cầu mật khẩu bao nhiêu ký tự và MFA?"},
    )
    assert r_spec.status_code == 200
    spec_data = r_spec.json()
    assert "v2.0" in spec_data["answer"]
    assert any(e["version"] == "v1.0" for e in spec_data["excluded_superseded_specs"])

    # A1: Generate Test Cases + Export Excel (.xlsx) + Export Jira CSV + Impact Analysis
    payload_tc = {
        "project_key": "FPT",
        "spec_name": "画面仕様書_Login_v2.0.xlsx",
        "screen_or_module": "SCR-001_Login",
        "spec_text": "SCR-001: パスワードは12文字以上. Khóa tài khoản sau 5 lần sai. Bắt buộc MFA TOTP. Session Timeout 30 phút.",
    }
    r_tc = client.post("/api/v1/solutions/fpt/spec/test-cases", json=payload_tc)
    assert r_tc.status_code == 200 and r_tc.json()["total_test_cases"] >= 4

    r_xlsx = client.post("/api/v1/solutions/fpt/spec/test-cases/export-xlsx", json=payload_tc)
    assert r_xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(r_xlsx.content))
    assert "Test_Cases" in wb.sheetnames and wb["Test_Cases"].max_row >= 5

    r_csv = client.post("/api/v1/solutions/fpt/spec/test-cases/export-jira-csv", json=payload_tc)
    assert r_csv.status_code == 200 and "TC-001" in r_csv.content.decode("utf-8-sig")

    r_imp = client.post(
        "/api/v1/solutions/fpt/spec/impact-analysis",
        json={
            "old_label": "v1.0",
            "new_label": "v2.0",
            "old_spec_text": "SCR-001: Mật khẩu tối thiểu 8 ký tự.",
            "new_spec_text": "SCR-001: Mật khẩu tối thiểu 12 ký tự và bắt buộc MFA.",
        },
    )
    assert r_imp.status_code == 200 and "SCR-001" in r_imp.json()["affected_components"]

    # A2: Legacy ODC Companion enforces strict cross-ODC isolation
    r_odc_ok = client.post(
        "/api/v1/solutions/fpt/odc/ask",
        json={"assigned_odc_id": "ODC-JP-BANK-01", "question": "COBOL Batch EOD Java 21 BigDecimal"},
    )
    assert r_odc_ok.status_code == 200 and r_odc_ok.json()["rls_blocked"] is False

    r_odc_cross = client.post(
        "/api/v1/solutions/fpt/odc/ask",
        json={"assigned_odc_id": "ODC-JP-BANK-01", "requested_odc_id": "ODC-EU-AUTO-02", "question": "Telemetry GDPR"},
    )
    assert r_odc_cross.status_code == 200 and r_odc_cross.json()["rls_blocked"] is True

    # A3: IDE MCP Gateway Configurator
    r_mcp = client.get("/api/v1/solutions/fpt/mcp/ide-config")
    assert r_mcp.status_code == 200
    assert "FPT CodeVista" in r_mcp.json()["supported_ides"]
    assert r_mcp.json()["security_guarantees"]["no_token_passthrough"] is True

    # A4: Internal Operations iKhiến (ISO 27001 / 42001 / CMMI L5)
    r_ops = client.post("/api/v1/solutions/fpt/ops/ask", json={"question": "ISO 27001 ISO 42001 CMMI Level 5"})
    assert r_ops.status_code == 200 and "ISO/IEC 42001" in r_ops.json()["answer"]

    # Axis B: Verify all 5 FPT Software Enterprise Verticals + 3 Vietnam Community Suites in app/core/verticals.py
    r_ent = client.get("/api/v1/solutions/verticals?axis=axis_b_enterprise")
    assert r_ent.status_code == 200
    ent_ids = {v["vertical_id"] for v in r_ent.json()["verticals"]}
    assert ent_ids == {"bfsi", "healthcare", "manufacturing", "automotive", "energy"}

    r_com = client.get("/api/v1/solutions/verticals?axis=axis_b_community")
    assert r_com.status_code == 200
    com_ids = {v["vertical_id"] for v in r_com.json()["verticals"]}
    assert com_ids == {"vn_household_tax", "vn_civic_legal_2tier", "vn_personal_vault"}

    # Healthcare & Personal Vault must enforce mandatory medical disclaimer
    r_hc = client.get("/api/v1/solutions/verticals/healthcare")
    assert r_hc.status_code == 200 and "bác sĩ" in (r_hc.json()["mandatory_disclaimer"] or "").lower()
