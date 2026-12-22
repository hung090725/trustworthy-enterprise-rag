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
