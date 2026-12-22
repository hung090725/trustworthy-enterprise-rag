"""Gói 1 — Trợ lý Hộ Kinh Doanh & Tiểu Thương (Kê khai Thuế 2026 – Hóa đơn OCR – Sổ sách Excel).

Enforces temporal regulation validity (NQ 198/2025/QH15, NĐ 70/2025/NĐ-CP) via app.rag.temporal
and filters out superseded lump-sum tax (thuế khoán) rules effective from 2026-01-01.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from io import BytesIO
import re
import threading
import unicodedata
import uuid
from typing import Any, Callable

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.ingestion.ocr import extract_pdf_text_via_gemini_ocr, normalize_vietnamese_ocr_text
from app.ingestion.security_scan import verify_file_signature
from app.rag.temporal import evaluate_document_freshness

# Tax rates reference for household businesses in Vietnam (VAT + PIT combined by sector)
TAX_CATEGORIES: dict[str, dict[str, Any]] = {
    "phan_phoi_hang_hoa": {
        "label": "Phân phối, cung cấp hàng hóa (bán lẻ/tạp hóa)",
        "vat_rate": 0.01,
        "pit_rate": 0.005,
        "total_rate": 0.015,
    },
    "dich_vu_xay_dung_khong_bao_thau": {
        "label": "Dịch vụ, xây dựng không bao thầu nguyên vật liệu",
        "vat_rate": 0.05,
        "pit_rate": 0.02,
        "total_rate": 0.07,
    },
    "san_xuat_van_tai_an_uong": {
        "label": "Sản xuất, vận tải, dịch vụ gắn với hàng hóa, ăn uống",
        "vat_rate": 0.03,
        "pit_rate": 0.015,
        "total_rate": 0.045,
    },
    "kinh_doanh_khac": {
        "label": "Hoạt động kinh doanh khác",
        "vat_rate": 0.02,
        "pit_rate": 0.01,
        "total_rate": 0.03,
    },
}

E_INVOICE_POS_THRESHOLD_VND = 1_000_000_000  # 1 tỷ đồng/năm theo NĐ 70/2025/NĐ-CP
TAX_EXEMPT_THRESHOLD_2026_VND = 200_000_000  # Ngưỡng tham chiếu miễn thuế GTGT/TNCN từ 2026


@dataclass(frozen=True)
class TemporalTaxRegulation:
    doc_code: str
    title: str
    article_ref: str
    content: str
    effective_from: datetime
    effective_to: datetime | None = None
    is_superseded: bool = False
    superseded_by: str | None = None


# Curated temporal regulation corpus separating active 2026 rules from superseded lump-sum rules
HOUSEHOLD_TAX_REGULATIONS_KB: tuple[TemporalTaxRegulation, ...] = (
    TemporalTaxRegulation(
        doc_code="NQ-198/2025/QH15",
        title="Nghị quyết 198/2025/QH15 về cơ chế, chính sách đặc biệt phát triển kinh tế tư nhân",
        article_ref="Điều 10, Khoản 6",
        content=(
            "Từ ngày 01/01/2026, hộ kinh doanh, cá nhân kinh doanh chính thức chấm dứt áp dụng phương pháp "
            "nộp thuế khoán; thực hiện tự kê khai, tự tính và nộp thuế theo doanh thu thực tế phát sinh "
            "và chế độ sổ sách kế toán đơn giản theo quy định pháp luật quản lý thuế."
        ),
        effective_from=datetime(2026, 1, 1, tzinfo=timezone.utc),
    ),
    TemporalTaxRegulation(
        doc_code="ND-70/2025/ND-CP",
        title="Nghị định 70/2025/NĐ-CP sửa đổi, bổ sung Nghị định 123/2020/NĐ-CP về hóa đơn, chứng từ",
        article_ref="Điều 1, Khoản 8 (Sửa đổi Điều 11 NĐ 123/2020)",
        content=(
            "Hộ kinh doanh, cá nhân kinh doanh có mức doanh thu hằng năm từ 01 tỷ đồng trở lên hoạt động "
            "bán hàng hóa, cung cấp dịch vụ trực tiếp đến người tiêu dùng (trung tâm thương mại, siêu thị, "
            "bán lẻ, ăn uống, nhà hàng, khách sạn, vận tải hành khách...) bắt buộc sử dụng hóa đơn điện tử "
            "khởi tạo từ máy tính tiền có kết nối chuyển dữ liệu điện tử với cơ quan thuế."
        ),
        effective_from=datetime(2025, 6, 1, tzinfo=timezone.utc),
    ),
    TemporalTaxRegulation(
        doc_code="HD-KE-KHAI-2026",
        title="Hướng dẫn mốc thông báo doanh thu thực tế & kê khai hộ kinh doanh năm 2026",
        article_ref="Mục II — Thời hạn kê khai & lưu trữ chứng từ",
        content=(
            "Hộ kinh doanh có doanh thu thực tế năm 2026 từ 01 tỷ đồng trở xuống thực hiện ghi chép sổ sách "
            "doanh thu thực tế hằng ngày và gửi thông báo/tờ khai doanh thu thực tế năm 2026 chậm nhất ngày "
            "31/01/2027. Hộ kê khai theo quý nộp hồ sơ chậm nhất ngày cuối cùng của tháng đầu quý tiếp theo "
            "(Quý IV/2026 hạn chót 30/01/2027); hộ kê khai theo tháng nộp chậm nhất ngày 20 của tháng tiếp theo."
        ),
        effective_from=datetime(2026, 1, 1, tzinfo=timezone.utc),
    ),
    TemporalTaxRegulation(
        doc_code="ND-125/2020/ND-CP",
        title="Nghị định 125/2020/NĐ-CP xử phạt vi phạm hành chính về thuế, hóa đơn",
        article_ref="Điều 13 & Điều 24",
        content=(
            "Nộp hồ sơ khai thuế quá thời hạn bị xử phạt từ cảnh cáo đến phạt tiền 2.000.000–25.000.000 đồng "
            "tùy số ngày chậm. Không lập hóa đơn khi bán hàng hóa, cung cấp dịch vụ thuộc diện bắt buộc "
            "bị xử phạt từ 10.000.000–20.000.000 đồng kèm truy thu thuế và tiền chậm nộp 0,03%/ngày."
        ),
        effective_from=datetime(2020, 12, 5, tzinfo=timezone.utc),
    ),
    # Superseded rule intentionally kept in KB so temporal engine proves it filters out obsolete lump-sum tax
    TemporalTaxRegulation(
        doc_code="TT-40/2021/TT-BTC-KHOAN",
        title="[HẾT HIỆU LỰC] Quy định phương pháp thuế khoán cũ tại Thông tư 40/2021/TT-BTC",
        article_ref="Điều 7 (Phương pháp khoán — ĐÃ BÃI BỎ)",
        content=(
            "Hộ kinh doanh nộp thuế theo phương pháp khoán không phải thực hiện chế độ kế toán, "
            "cơ quan thuế ấn định mức doanh thu khoán ổn định cả năm."
        ),
        effective_from=datetime(2021, 8, 1, tzinfo=timezone.utc),
        effective_to=datetime(2025, 12, 31, 23, 59, 59, tzinfo=timezone.utc),
        is_superseded=True,
        superseded_by="NQ-198/2025/QH15",
    ),
)


@dataclass(frozen=True)
class InvoiceEntry:
    entry_id: str
    tenant_id: str
    entry_type: str  # ban_hang | mua_hang
    invoice_date: str  # YYYY-MM-DD
    item_name: str
    quantity: float
    unit_price_vnd: int
    total_amount_vnd: int
    tax_category: str
    invoice_no: str
    counterparty: str
    source_channel: str  # web_upload | web_text | zalo_oa | camera_ocr
    raw_excerpt: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "tenant_id": self.tenant_id,
            "entry_type": self.entry_type,
            "invoice_date": self.invoice_date,
            "item_name": self.item_name,
            "quantity": self.quantity,
            "unit_price_vnd": self.unit_price_vnd,
            "total_amount_vnd": self.total_amount_vnd,
            "tax_category": self.tax_category,
            "tax_category_label": TAX_CATEGORIES.get(self.tax_category, TAX_CATEGORIES["phan_phoi_hang_hoa"])["label"],
            "invoice_no": self.invoice_no,
            "counterparty": self.counterparty,
            "source_channel": self.source_channel,
            "raw_excerpt": self.raw_excerpt,
            "created_at": self.created_at,
        }


_AMOUNT_RE = re.compile(
    r"(?P<num>\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)\s*(?P<unit>triệu|tr|trieu|nghìn|ngàn|nghin|k|vnđ|vnd|đồng|dong|đ)?",
    re.IGNORECASE,
)
_DATE_RE = re.compile(r"\b(?P<d>\d{1,2})[/-](?P<m>\d{1,2})[/-](?P<y>20\d{2})\b")
_QTY_RE = re.compile(r"\b(?P<q>\d+(?:[.,]\d+)?)\s*(?:thùng|hộp|kg|cái|chiếc|chai|gói|bộ|suất|ly|tô|bát|mét|lít|cuốn|bao)\b", re.I)
_INV_NO_RE = re.compile(r"(?:số\s*(?:hđ|hóa\s*đơn)|hđ|inv)\s*[:#-]?\s*([A-Z0-9/-]{3,24})", re.I)


def _strip_accents(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn").lower()


def _parse_vnd_amount(text: str) -> int:
    """Extract the largest realistic VND monetary amount from OCR/text Vietnamese receipts."""
    best = 0
    for m in _AMOUNT_RE.finditer(text):
        raw_num = m.group("num")
        unit = (m.group("unit") or "").lower()
        if not unit and len(re.sub(r"[.,]", "", raw_num)) < 4:
            # Ignore small bare integers like quantities or dates
            continue
        if unit in {"triệu", "tr", "trieu"}:
            val = int(round(float(raw_num.replace(",", ".")) * 1_000_000))
        elif unit in {"nghìn", "ngàn", "nghin", "k"}:
            val = int(round(float(raw_num.replace(",", ".")) * 1_000))
        else:
            digits = re.sub(r"[.,]", "", raw_num)
            if not digits.isdigit():
                continue
            val = int(digits)
        if 1_000 <= val <= 500_000_000_000 and val > best:
            best = val
    return best


def _infer_tax_category(text: str) -> str:
    folded = _strip_accents(text)
    if any(k in folded for k in ("an uong", "ca phe", "pho", "bun", "com", "nha hang", "quan an", "van tai", "gia cong", "san xuat")):
        return "san_xuat_van_tai_an_uong"
    if any(k in folded for k in ("dich vu", "sua chua", "cat toc", "spa", "tu van", "thue phong", "khach san", "luu tru")):
        return "dich_vu_xay_dung_khong_bao_thau"
    return "phan_phoi_hang_hoa"


def parse_invoice_from_text(
    raw_text: str,
    *,
    tenant_id: str,
    entry_type: str | None = None,
    tax_category: str | None = None,
    source_channel: str = "web_text",
) -> InvoiceEntry:
    """Parse structured Vietnamese receipt/invoice fields from OCR text or Zalo quick message."""
    cleaned = normalize_vietnamese_ocr_text(raw_text)
    folded = _strip_accents(cleaned)

    inferred_type = entry_type
    if inferred_type not in {"ban_hang", "mua_hang"}:
        if any(k in folded for k in ("mua ", "nhap hang", "chi phi", "phieu chi", "nha cung cap", "hoa don dau vao")):
            inferred_type = "mua_hang"
        else:
            inferred_type = "ban_hang"

    # Extract date (default today)
    inv_date = date.today().isoformat()
    dm = _DATE_RE.search(cleaned)
    if dm:
        try:
            d, m, y = int(dm.group("d")), int(dm.group("m")), int(dm.group("y"))
            inv_date = date(y, m, d).isoformat()
        except ValueError:
            pass

    total_vnd = _parse_vnd_amount(cleaned)
    qty = 1.0
    qm = _QTY_RE.search(cleaned)
    if qm:
        try:
            qty = max(0.01, float(qm.group("q").replace(",", ".")))
        except ValueError:
            qty = 1.0
    unit_price = int(round(total_vnd / qty)) if total_vnd > 0 else 0

    inv_no = ""
    im = _INV_NO_RE.search(cleaned)
    if im:
        inv_no = im.group(1).strip()
    else:
        inv_no = f"HD-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:4].upper()}"

    # Derive concise item summary from first meaningful line
    first_line = next((ln.strip(" -•|") for ln in cleaned.splitlines() if ln.strip()), "Hàng hóa / Dịch vụ")
    item_name = re.sub(r"\s+", " ", first_line)[:110]

    cat = tax_category if tax_category in TAX_CATEGORIES else _infer_tax_category(cleaned)
    counterparty = "Khách lẻ" if inferred_type == "ban_hang" else "Nhà cung cấp"

    return InvoiceEntry(
        entry_id=str(uuid.uuid4()),
        tenant_id=tenant_id,
        entry_type=inferred_type,
        invoice_date=inv_date,
        item_name=item_name,
        quantity=qty,
        unit_price_vnd=unit_price,
        total_amount_vnd=total_vnd,
        tax_category=cat,
        invoice_no=inv_no,
        counterparty=counterparty,
        source_channel=source_channel,
        raw_excerpt=cleaned[:280],
        created_at=datetime.now(timezone.utc).isoformat(),
    )


def extract_invoice_from_image_bytes(
    raw_bytes: bytes,
    filename: str,
    *,
    tenant_id: str,
    entry_type: str | None = None,
    tax_category: str | None = None,
    source_channel: str = "camera_ocr",
    ocr_fn: Callable[[bytes, str], str] | None = None,
) -> InvoiceEntry:
    """Security-scan receipt image/PDF, run Vietnamese Vision OCR, and parse structured invoice fields."""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".jpg"
    verify_file_signature(raw_bytes, ext, filename)
    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".pdf": "application/pdf",
    }
    if ocr_fn is not None:
        ocr_text = ocr_fn(raw_bytes, filename)
    else:
        ocr_text = extract_pdf_text_via_gemini_ocr(
            raw_bytes,
            filename,
            mime_type=mime_map.get(ext, "image/jpeg"),
            preserve_tables=True,
        )
    return parse_invoice_from_text(
        ocr_text,
        tenant_id=tenant_id,
        entry_type=entry_type,
        tax_category=tax_category,
        source_channel=source_channel,
    )


def get_upcoming_tax_deadlines(
    *,
    annual_revenue_vnd: int,
    as_of: date | None = None,
) -> list[dict[str, Any]]:
    """Compute legally grounded 2026–2027 tax filing deadlines & penalty warnings for household businesses."""
    today = as_of or date.today()
    deadlines: list[dict[str, Any]] = []

    # 1. Special 2026 transition milestone: Jan 31, 2027 for households with <= 1B VND revenue in 2026
    d_2027_rev = date(2027, 1, 31)
    days_rev = (d_2027_rev - today).days
    deadlines.append(
        {
            "code": "THONG_BAO_DOANH_THU_2026",
            "title": "Hạn thông báo doanh thu thực tế năm 2026 (Hộ doanh thu ≤ 1 tỷ đồng)",
            "due_date": d_2027_rev.isoformat(),
            "days_remaining": days_rev,
            "severity": "urgent" if 0 <= days_rev <= 45 else ("overdue" if days_rev < 0 else "upcoming"),
            "applicable": annual_revenue_vnd <= E_INVOICE_POS_THRESHOLD_VND,
            "legal_basis": "NQ 198/2025/QH15 & Hướng dẫn kê khai doanh thu thực tế 2026",
            "action_required": "Tổng hợp bảng kê doanh thu 12 tháng năm 2026 và gửi cơ quan thuế quản lý trực tiếp.",
        }
    )

    # 2. Quarterly Q4/2026 declaration: Jan 30, 2027
    d_q4 = date(2027, 1, 30)
    days_q4 = (d_q4 - today).days
    deadlines.append(
        {
            "code": "TO_KHAI_QUY_4_2026",
            "title": "Hạn nộp Tờ khai thuế Quý IV/2026 (Mẫu 01/CNKD — Hộ kê khai theo quý)",
            "due_date": d_q4.isoformat(),
            "days_remaining": days_q4,
            "severity": "urgent" if 0 <= days_q4 <= 45 else ("overdue" if days_q4 < 0 else "upcoming"),
            "applicable": True,
            "legal_basis": "Luật Quản lý thuế & Nghị quyết 198/2025/QH15",
            "action_required": "Kê khai doanh thu thực tế Quý IV/2026 qua eTax Mobile / Cổng Thuế điện tử.",
        }
    )

    # 3. E-invoice from POS (cash register) compliance check under Decree 70/2025/ND-CP
    ratio = round((annual_revenue_vnd / E_INVOICE_POS_THRESHOLD_VND) * 100, 1) if annual_revenue_vnd else 0.0
    deadlines.append(
        {
            "code": "HDDT_MAY_TINH_TIEN_ND70",
            "title": "Nghĩa vụ Hóa đơn điện tử khởi tạo từ máy tính tiền (Ngưỡng 1 tỷ đồng/năm)",
            "due_date": "Áp dụng liên tục từ 01/06/2025 & 01/01/2026",
            "days_remaining": 0,
            "severity": "urgent" if annual_revenue_vnd >= E_INVOICE_POS_THRESHOLD_VND else (
                "warning" if annual_revenue_vnd >= 800_000_000 else "info"
            ),
            "applicable": True,
            "legal_basis": "Nghị định 70/2025/NĐ-CP (Điều 1, Khoản 8)",
            "action_required": (
                f"ĐÃ ĐẠT {ratio}% ngưỡng 1 tỷ đồng! Bắt buộc đăng ký và xuất Hóa đơn điện tử từ máy tính tiền kết nối CQT để tránh phạt 10–20 triệu đồng."
                if annual_revenue_vnd >= E_INVOICE_POS_THRESHOLD_VND
                else f"Hiện đạt {ratio}% ngưỡng 1 tỷ đồng. Tiếp tục ghi sổ doanh thu hằng ngày; khi vượt 1 tỷ đồng sẽ phải chuyển sang HĐĐT máy tính tiền."
            ),
        }
    )
    return deadlines


def query_tax_regulations_temporal(
    question: str,
    *,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    """Answer household tax questions strictly using IN-EFFECT regulations from temporal.py (blocking old lump-sum rules)."""
    now = as_of or datetime.now(timezone.utc)
    q_tokens = set(re.findall(r"\w+", _strip_accents(question)))

    active_matches: list[tuple[int, TemporalTaxRegulation, str]] = []
    blocked_superseded: list[dict[str, str]] = []

    for reg in HOUSEHOLD_TAX_REGULATIONS_KB:
        freshness = evaluate_document_freshness(
            effective_from=reg.effective_from,
            effective_to=reg.effective_to,
            is_superseded=reg.is_superseded,
            as_of=now,
        )
        reg_tokens = set(re.findall(r"\w+", _strip_accents(f"{reg.title} {reg.content} {reg.doc_code}")))
        overlap = len(q_tokens & reg_tokens)
        if freshness.status in {"expired", "superseded"}:
            if overlap >= 2 or "khoan" in q_tokens:
                blocked_superseded.append(
                    {
                        "doc_code": reg.doc_code,
                        "title": reg.title,
                        "status": freshness.status,
                        "warning": freshness.staleness_warning or "Văn bản đã hết hiệu lực.",
                        "superseded_by": reg.superseded_by or "",
                    }
                )
            continue
        active_matches.append((overlap, reg, freshness.status))

    active_matches.sort(key=lambda x: -x[0])
    selected = [m for m in active_matches if m[0] > 0][:3] or active_matches[:2]

    citations = [
        {
            "doc_code": reg.doc_code,
            "title": reg.title,
            "article_ref": reg.article_ref,
            "effective_from": reg.effective_from.date().isoformat(),
            "freshness_status": status,
            "quote": reg.content,
        }
        for _score, reg, status in selected
    ]
    summary_parts = [f"• [{c['doc_code']} — {c['article_ref']}] {c['quote']}" for c in citations]
    if blocked_superseded:
        summary_parts.append(
            f"\n⚠ Lưu ý hiệu lực: Đã tự động LOẠI BỎ {len(blocked_superseded)} quy định cũ đã hết hiệu lực "
            f"({', '.join(b['doc_code'] for b in blocked_superseded)}) để tránh trộn quy định thuế khoán cũ."
        )

    return {
        "as_of": now.date().isoformat(),
        "status": "verified",
        "answer": "\n".join(summary_parts),
        "citations": citations,
        "excluded_obsolete_regulations": blocked_superseded,
    }


class HouseholdLedgerStore:
    """Tenant-isolated ledger for household business receipts, revenue tracking, and tax estimation."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, list[InvoiceEntry]] = {}

    def add_entry(self, entry: InvoiceEntry) -> InvoiceEntry:
        with self._lock:
            self._entries.setdefault(entry.tenant_id, []).append(entry)
        return entry

    def list_entries(self, tenant_id: str) -> list[InvoiceEntry]:
        with self._lock:
            return list(self._entries.get(tenant_id, []))

    def clear_tenant(self, tenant_id: str) -> None:
        with self._lock:
            self._entries.pop(tenant_id, None)

    def summarize(self, tenant_id: str, *, as_of: date | None = None) -> dict[str, Any]:
        entries = self.list_entries(tenant_id)
        revenue_vnd = sum(e.total_amount_vnd for e in entries if e.entry_type == "ban_hang")
        expense_vnd = sum(e.total_amount_vnd for e in entries if e.entry_type == "mua_hang")

        # Estimate VAT + PIT only on sales above exempt reference threshold
        estimated_vat_vnd = 0
        estimated_pit_vnd = 0
        if revenue_vnd > TAX_EXEMPT_THRESHOLD_2026_VND:
            for e in entries:
                if e.entry_type != "ban_hang":
                    continue
                cfg = TAX_CATEGORIES.get(e.tax_category, TAX_CATEGORIES["phan_phoi_hang_hoa"])
                estimated_vat_vnd += int(round(e.total_amount_vnd * cfg["vat_rate"]))
                estimated_pit_vnd += int(round(e.total_amount_vnd * cfg["pit_rate"]))

        return {
            "tenant_id": tenant_id,
            "total_entries": len(entries),
            "sales_count": sum(1 for e in entries if e.entry_type == "ban_hang"),
            "purchase_count": sum(1 for e in entries if e.entry_type == "mua_hang"),
            "total_revenue_vnd": revenue_vnd,
            "total_expense_vnd": expense_vnd,
            "net_cashflow_vnd": revenue_vnd - expense_vnd,
            "e_invoice_threshold_vnd": E_INVOICE_POS_THRESHOLD_VND,
            "e_invoice_threshold_percent": round((revenue_vnd / E_INVOICE_POS_THRESHOLD_VND) * 100, 2),
            "requires_pos_e_invoice": revenue_vnd >= E_INVOICE_POS_THRESHOLD_VND,
            "estimated_vat_vnd": estimated_vat_vnd,
            "estimated_pit_vnd": estimated_pit_vnd,
            "estimated_total_tax_vnd": estimated_vat_vnd + estimated_pit_vnd,
            "deadlines": get_upcoming_tax_deadlines(annual_revenue_vnd=revenue_vnd, as_of=as_of),
            "entries": [e.to_dict() for e in reversed(entries)],
        }


household_ledger_store = HouseholdLedgerStore()


def export_household_ledger_xlsx(tenant_id: str, *, business_name: str = "Hộ Kinh Doanh") -> bytes:
    """Export multi-sheet Vietnamese Revenue & Tax Declaration Book (.xlsx) compliant with 2026 self-filing."""
    summary = household_ledger_store.summarize(tenant_id)
    entries = household_ledger_store.list_entries(tenant_id)

    wb = Workbook()
    header_fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    # Sheet 1: Detailed Revenue & Expense Book
    ws1 = wb.active
    ws1.title = "So_Chi_Tiet_Doanh_Thu"
    ws1.append([f"SỔ CHI TIẾT DOANH THU & CHỨNG TỪ — {business_name} (TỰ KÊ KHAI 2026)"])
    ws1["A1"].font = Font(bold=True, size=13)
    ws1.append(["Căn cứ pháp lý: Nghị quyết 198/2025/QH15 & Nghị định 70/2025/NĐ-CP"])
    ws1.append([])

    headers = [
        "STT",
        "Ngày chứng từ",
        "Số hóa đơn",
        "Loại giao dịch",
        "Mặt hàng / Nội dung",
        "Số lượng",
        "Đơn giá (VNĐ)",
        "Thành tiền (VNĐ)",
        "Nhóm ngành tính thuế",
        "Kênh nhập",
    ]
    ws1.append(headers)
    for cell in ws1[4]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for idx, e in enumerate(entries, start=1):
        cat_label = TAX_CATEGORIES.get(e.tax_category, TAX_CATEGORIES["phan_phoi_hang_hoa"])["label"]
        ws1.append(
            [
                idx,
                e.invoice_date,
                e.invoice_no,
                "Bán hàng (Doanh thu)" if e.entry_type == "ban_hang" else "Mua hàng (Chi phí)",
                e.item_name,
                e.quantity,
                e.unit_price_vnd,
                e.total_amount_vnd,
                cat_label,
                e.source_channel,
            ]
        )

    # Sheet 2: Tax Obligation Summary
    ws2 = wb.create_sheet("Tong_Hop_Nghia_Vu_Thue")
    ws2.append(["CHỈ TIÊU TỔNG HỢP KÊ KHAI THUẾ 2026", "GIÁ TRỊ"])
    for cell in ws2[1]:
        cell.fill = header_fill
        cell.font = header_font
    ws2.append(["Tên hộ kinh doanh", business_name])
    ws2.append(["Tổng doanh thu bán hàng (VNĐ)", summary["total_revenue_vnd"]])
    ws2.append(["Tổng chi phí đầu vào (VNĐ)", summary["total_expense_vnd"]])
    ws2.append(["Chênh lệch thu - chi (VNĐ)", summary["net_cashflow_vnd"]])
    ws2.append(["Tỷ lệ so với ngưỡng 1 tỷ đồng HĐĐT máy tính tiền (%)", summary["e_invoice_threshold_percent"]])
    ws2.append(["Bắt buộc HĐĐT máy tính tiền (NĐ 70/2025)", "CÓ" if summary["requires_pos_e_invoice"] else "CHƯA BẮT BUỘC"])
    ws2.append(["Thuế GTGT ước tính tham khảo (VNĐ)", summary["estimated_vat_vnd"]])
    ws2.append(["Thuế TNCN ước tính tham khảo (VNĐ)", summary["estimated_pit_vnd"]])
    ws2.append(["Tổng thuế ước tính tham khảo (VNĐ)", summary["estimated_total_tax_vnd"]])

    # Sheet 3: Filing Deadlines
    ws3 = wb.create_sheet("Lich_Nhac_Ke_Khai")
    ws3.append(["Mã mốc", "Nội dung nghĩa vụ", "Hạn chót", "Còn lại (ngày)", "Căn cứ pháp lý", "Hành động khuyến nghị"])
    for cell in ws3[1]:
        cell.fill = header_fill
        cell.font = header_font
    for dl in summary["deadlines"]:
        ws3.append(
            [
                dl["code"],
                dl["title"],
                dl["due_date"],
                dl["days_remaining"],
                dl["legal_basis"],
                dl["action_required"],
            ]
        )

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()
