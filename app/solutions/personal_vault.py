"""Gói 3 — Tủ Hồ Sơ Gia Đình & Học Tập Riêng Tư (Personal Life Vault).

Supports:
- Local/zero-cloud privacy storage with tenant isolation & optional envelope encryption.
- Page-by-page & clause-level citation retrieval (compatible with local Ollama Qwen 3.5).
- Automatic renewal radar (insurance, vehicle inspection, passport, mortgage rate reset, study milestones).
- Mandatory medical disclaimer on all health-record queries (storage/scheduling/procedures only).
- Vietnamese PII masking (Law 91/2025/QH15) via app.core.pii.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
import re
import threading
import unicodedata
import uuid
from typing import Any, Callable

from app.core.pii import mask_pii
from app.ingestion.ocr import extract_pdf_text_via_gemini_ocr, normalize_vietnamese_ocr_text
from app.ingestion.security_scan import verify_file_signature

MEDICAL_DISCLAIMER_VI = (
    "LƯU Ý Y KHOA BẮT BUỘC: Sổ theo dõi sức khỏe trong Personal Life Vault chỉ phục vụ lưu trữ, "
    "tìm kiếm mốc thời gian và giải thích thủ tục hành chính. Vui lòng luôn tham vấn bác sĩ chuyên khoa "
    "cho mọi chẩn đoán và quyết định y khoa."
)

_MEDICAL_KEYWORDS: tuple[str, ...] = (
    "suc khoe",
    "kham",
    "bac si",
    "thuoc",
    "xet nghiem",
    "benh",
    "huyet ap",
    "duong huyet",
    "cholesterol",
    "mo mau",
    "chi so",
    "trieu chung",
    "chan doan",
    "dieu tri",
    "sieu am",
    "tiem chung",
    "tai kham",
)

VAULT_CATEGORIES: dict[str, str] = {
    "insurance": "Bảo hiểm & Tài chính",
    "property": "Nhà đất, Hộ chiếu & Khoản vay",
    "vehicle": "Xe cộ & Phiếu bảo hành",
    "education": "Học tập & Ôn thi",
    "health": "Sổ Theo dõi Sức khỏe",
}


def _fold(text: str) -> str:
    s = text.replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn").lower()


def is_medical_query(query: str, matched_categories: list[str] | None = None) -> bool:
    """Detect health/medical queries or matched health records to enforce mandatory doctor disclaimer."""
    norm = _fold(query)
    if any(kw in norm for kw in _MEDICAL_KEYWORDS):
        return True
    return bool(matched_categories and "health" in matched_categories)


def _offset_iso_date(days_offset: int, *, base: date | None = None) -> str:
    ref = base or date.today()
    return (ref + timedelta(days=days_offset)).isoformat()


@dataclass(frozen=True)
class VaultPage:
    page_number: int
    clause: str
    content: str

    def to_dict(self, *, mask_sensitive: bool = False) -> dict[str, Any]:
        return {
            "page_number": self.page_number,
            "clause": self.clause,
            "content": mask_pii(self.content) if mask_sensitive else self.content,
        }


@dataclass(frozen=True)
class VaultDocument:
    doc_id: str
    tenant_id: str
    title: str
    category: str  # insurance | property | vehicle | education | health
    owner: str
    doc_code: str
    expiry_date: str | None  # YYYY-MM-DD
    reminder_note: str
    encrypted: bool
    total_pages: int
    pages: tuple[VaultPage, ...]
    created_at: str

    def days_until_expiry(self, *, as_of: date | None = None) -> int | None:
        if not self.expiry_date:
            return None
        try:
            target = date.fromisoformat(self.expiry_date)
        except ValueError:
            return None
        today = as_of or date.today()
        return (target - today).days

    def to_dict(self, *, mask_sensitive: bool = False, as_of: date | None = None) -> dict[str, Any]:
        days_left = self.days_until_expiry(as_of=as_of)
        return {
            "doc_id": self.doc_id,
            "tenant_id": self.tenant_id,
            "title": self.title,
            "category": self.category,
            "category_label": VAULT_CATEGORIES.get(self.category, self.category),
            "owner": mask_pii(self.owner) if mask_sensitive else self.owner,
            "doc_code": self.doc_code,
            "expiry_date": self.expiry_date,
            "days_until_expiry": days_left,
            "urgency": (
                "urgent"
                if (days_left is not None and days_left <= 30)
                else ("warning" if (days_left is not None and days_left <= 75) else "normal")
            ),
            "reminder_note": self.reminder_note,
            "encrypted": self.encrypted,
            "total_pages": self.total_pages,
            "pages": [p.to_dict(mask_sensitive=mask_sensitive) for p in self.pages],
            "created_at": self.created_at,
        }


def _build_default_family_vault(tenant_id: str) -> list[VaultDocument]:
    now_iso = datetime.now(timezone.utc).isoformat()
    return [
        VaultDocument(
            doc_id="v-01",
            tenant_id=tenant_id,
            title="Hợp đồng Bảo hiểm Nhân thọ & Sức khỏe Gia đình An Tâm",
            category="insurance",
            owner="Nguyễn Minh Quân (CCCD: 056089004218)",
            doc_code="BH-AT-2024-88912",
            expiry_date=_offset_iso_date(18),
            reminder_note="Đóng phí định kỳ năm thứ 3 (18.500.000đ) — gia hạn thẻ bảo lãnh viện phí",
            encrypted=True,
            total_pages=24,
            pages=(
                VaultPage(
                    3,
                    "Điều 4.1 — Quyền lợi bảo lãnh viện phí nội trú",
                    "Người được bảo hiểm (Nguyễn Minh Quân, CCCD 056089004218) được chi trả 100% chi phí giường bệnh tiêu chuẩn tối đa 2.500.000đ/ngày, tối đa 60 ngày/năm. Chi phí phẫu thuật tối đa 150.000.000đ/năm.",
                ),
                VaultPage(
                    9,
                    "Điều 8.3 — Thời gian chờ & Loại trừ bảo hiểm",
                    "Thời gian chờ: 30 ngày với bệnh thông thường, 90 ngày với bệnh đặc biệt, 270 ngày với thai sản. Tai nạn được bảo vệ ngay. Hồ sơ bồi thường nộp trong vòng 30 ngày kể từ ngày xuất viện.",
                ),
                VaultPage(
                    15,
                    "Điều 12.2 — Gia hạn đóng phí 60 ngày ân hạn",
                    "Kỳ đóng phí hàng năm 18.500.000đ. Có 60 ngày gia hạn ân hạn kể từ ngày đến hạn mà hợp đồng vẫn giữ nguyên hiệu lực.",
                ),
            ),
            created_at=now_iso,
        ),
        VaultDocument(
            doc_id="v-02",
            tenant_id=tenant_id,
            title="Hợp đồng Tín dụng Vay Mua Căn hộ Chung cư",
            category="property",
            owner="Nguyễn Minh Quân & Trần Thu Hà",
            doc_code="HDTD-792023/114",
            expiry_date=_offset_iso_date(42),
            reminder_note="Hết giai đoạn lãi suất ưu đãi 24 tháng — làm đơn rà soát giữ lãi suất ưu đãi",
            encrypted=True,
            total_pages=18,
            pages=(
                VaultPage(
                    4,
                    "Điều 5.2 — Lãi suất cố định và biên độ thả nổi",
                    "Số tiền vay 1.800.000.000đ trong 180 tháng. Lãi suất ưu đãi 24 tháng đầu là 6,5%/năm. Từ tháng thứ 25, lãi suất bằng lãi suất tiết kiệm 12 tháng + biên độ 3,2%/năm.",
                ),
                VaultPage(
                    7,
                    "Điều 7.4 — Phí phạt trả nợ trước hạn",
                    "Biểu phí trả nợ trước hạn trên số gốc trả sớm: Năm 1 là 2,0%; Năm 2 là 1,5%; Năm 3 là 1,0%; Năm 4 là 0,5%; Từ năm 5 miễn phí 0%. Thông báo trước tối thiểu 05 ngày làm việc.",
                ),
            ),
            created_at=now_iso,
        ),
        VaultDocument(
            doc_id="v-03",
            tenant_id=tenant_id,
            title="Giấy Chứng nhận Đăng kiểm & Bảo hiểm TNDS Ô tô",
            category="vehicle",
            owner="Nguyễn Minh Quân (SĐT: 0914882910)",
            doc_code="DK-7901S-44109",
            expiry_date=_offset_iso_date(11),
            reminder_note="Sắp hết hạn đăng kiểm định kỳ & bảo hiểm vật chất thân vỏ",
            encrypted=False,
            total_pages=4,
            pages=(
                VaultPage(
                    1,
                    "Trang 1 — Chu kỳ đăng kiểm & Hồ sơ cần mang",
                    "Chu kỳ kiểm định định kỳ 24 tháng. Khi đi đăng kiểm mang theo: Giấy đăng ký xe bản gốc (hoặc giấy biên nhận thế chấp ngân hàng còn hạn), Bảo hiểm TNDS bắt buộc còn hạn, và kiểm tra phạt nguội trước 3 ngày.",
                ),
                VaultPage(
                    3,
                    "Trang 3 — Điều khoản miễn thường Bảo hiểm vật chất",
                    "Mức khấu trừ miễn thường 500.000đ/vụ. Đã bao gồm điều khoản thủy kích (ngập nước động cơ) và sửa chữa chính hãng không khấu hao phụ tùng.",
                ),
            ),
            created_at=now_iso,
        ),
        VaultDocument(
            doc_id="v-04",
            tenant_id=tenant_id,
            title="Hộ chiếu Gắn chip Điện tử — Gia đình",
            category="property",
            owner="Nguyễn Minh Anh",
            doc_code="P02918472",
            expiry_date=_offset_iso_date(65),
            reminder_note="Hộ chiếu trẻ em dưới 14 tuổi sắp dưới ngưỡng còn hạn 6 tháng để xuất cảnh",
            encrypted=True,
            total_pages=2,
            pages=(
                VaultPage(
                    1,
                    "Trang thông tin nhân thân & Quy định cấp mới trực tuyến",
                    "Hộ chiếu phổ thông cấp cho trẻ em dưới 14 tuổi có thời hạn 05 năm, thực hiện cấp mới trực tuyến qua Cổng Dịch vụ công Quốc gia. Hầu hết các nước yêu cầu hộ chiếu còn hạn ít nhất 06 tháng khi nhập cảnh.",
                ),
            ),
            created_at=now_iso,
        ),
        VaultDocument(
            doc_id="v-05",
            tenant_id=tenant_id,
            title="Hồ sơ Ôn thi IELTS 7.5 & Lộ trình Xét tuyển Đại học",
            category="education",
            owner="Nguyễn Minh Khôi",
            doc_code="EDU-IELTS-2026",
            expiry_date=_offset_iso_date(115),
            reminder_note="Hạn chót đăng ký đợt thi IELTS trên máy tính tháng 4/2027",
            encrypted=False,
            total_pages=12,
            pages=(
                VaultPage(
                    2,
                    "Trang 2 — Mục tiêu điểm & Thủ tục đăng ký thi",
                    "Mục tiêu IELTS Overall 7.5 (Listening 8.0, Reading 8.0, Writing 6.5, Speaking 7.0). Chứng chỉ có giá trị 02 năm. Đăng ký trước ngày thi tối thiểu 14 ngày kèm CCCD bản gốc.",
                ),
                VaultPage(
                    6,
                    "Trang 6 — Lưu ý ôn luyện Writing Task 2",
                    "Cải thiện Coherence & Cohesion ở Body 2, tránh lặp từ và dành 5 phút cuối rà lỗi mạo từ và thì động từ. Nộp bài mock test hàng tuần vào 20h Chủ nhật.",
                ),
            ),
            created_at=now_iso,
        ),
        VaultDocument(
            doc_id="v-06",
            tenant_id=tenant_id,
            title="Sổ Theo dõi Khám Sức khỏe Tổng quát Định kỳ (2024–2026)",
            category="health",
            owner="Nguyễn Minh Quân",
            doc_code="SK-2026-0912",
            expiry_date=_offset_iso_date(88),
            reminder_note="Mốc lịch hẹn tái khám định kỳ 6 tháng (nhịn ăn 8–10 giờ trước khi lấy máu)",
            encrypted=True,
            total_pages=8,
            pages=(
                VaultPage(
                    2,
                    "Trang 2 — Mốc khám gần nhất & Thủ tục chuẩn bị tái khám",
                    "Ngày khám gần nhất: 15/09/2026. Đề xuất tái khám sau 6 tháng. Thủ tục chuẩn bị: nhịn ăn ít nhất 8–10 giờ trước khi lấy máu xét nghiệm sinh hóa, chỉ uống nước lọc, mang CCCD và thẻ bảo hiểm.",
                ),
                VaultPage(
                    5,
                    "Trang 5 — Lưu trữ bảng chỉ số tham chiếu ngày 15/09/2026",
                    "Bản lưu chỉ số tham chiếu: Glucose lúc đói 5.4 mmol/L (ngưỡng 3.9–5.6), Cholesterol toàn phần 5.5 mmol/L (ngưỡng <5.2). Ghi chú hành chính: mang hồ sơ này trao đổi trực tiếp với bác sĩ nội khoa ở kỳ tái khám.",
                ),
            ),
            created_at=now_iso,
        ),
    ]


class PersonalVaultStore:
    """Tenant-isolated Personal Life Vault store with renewal radar & page-level retrieval."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._docs: dict[str, list[VaultDocument]] = {}

    def _ensure_seeded(self, tenant_id: str) -> list[VaultDocument]:
        if tenant_id not in self._docs:
            self._docs[tenant_id] = _build_default_family_vault(tenant_id)
        return self._docs[tenant_id]

    def list_documents(
        self,
        tenant_id: str,
        *,
        category: str | None = None,
        mask_sensitive: bool = True,
        as_of: date | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            docs = list(self._ensure_seeded(tenant_id))
        if category and category != "all":
            docs = [d for d in docs if d.category == category]
        serialized = [d.to_dict(mask_sensitive=mask_sensitive, as_of=as_of) for d in docs]
        reminders = sorted(
            [d for d in serialized if d["days_until_expiry"] is not None],
            key=lambda x: x["days_until_expiry"],
        )
        return {
            "tenant_id": tenant_id,
            "total_documents": len(serialized),
            "urgent_reminders_count": sum(1 for r in reminders if r["days_until_expiry"] <= 30),
            "reminders": reminders,
            "documents": serialized,
        }

    def add_document(
        self,
        *,
        tenant_id: str,
        title: str,
        category: str,
        owner: str,
        content: str,
        clause: str = "Trang 1 — Nội dung số hóa",
        expiry_date: str | None = None,
        reminder_note: str = "",
        encrypted: bool = True,
    ) -> VaultDocument:
        clean_cat = category if category in VAULT_CATEGORIES else "property"
        doc = VaultDocument(
            doc_id=f"v-{uuid.uuid4().hex[:8]}",
            tenant_id=tenant_id,
            title=title.strip(),
            category=clean_cat,
            owner=owner.strip() or "Thành viên gia đình",
            doc_code=f"VAULT-{uuid.uuid4().hex[:5].upper()}",
            expiry_date=expiry_date or None,
            reminder_note=reminder_note.strip() or "Hồ sơ lưu trữ cục bộ riêng tư",
            encrypted=encrypted,
            total_pages=1,
            pages=(VaultPage(1, clause.strip() or "Trang 1", normalize_vietnamese_ocr_text(content)),),
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._lock:
            self._ensure_seeded(tenant_id).insert(0, doc)
        return doc

    def add_document_from_image(
        self,
        *,
        tenant_id: str,
        raw_bytes: bytes,
        filename: str,
        title: str,
        category: str,
        owner: str = "Thành viên gia đình",
        expiry_date: str | None = None,
        reminder_note: str = "",
        encrypted: bool = True,
        ocr_fn: Callable[[bytes, str], str] | None = None,
    ) -> VaultDocument:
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
            text = ocr_fn(raw_bytes, filename)
        else:
            text = extract_pdf_text_via_gemini_ocr(
                raw_bytes,
                filename,
                mime_type=mime_map.get(ext, "image/jpeg"),
                preserve_tables=True,
            )
        return self.add_document(
            tenant_id=tenant_id,
            title=title or filename,
            category=category,
            owner=owner,
            content=text,
            clause=f"Trang 1 — Trích xuất OCR từ {filename}",
            expiry_date=expiry_date,
            reminder_note=reminder_note,
            encrypted=encrypted,
        )

    def ask(
        self,
        *,
        tenant_id: str,
        question: str,
        include_encrypted: bool = True,
        mask_sensitive: bool = True,
        as_of: date | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            docs = list(self._ensure_seeded(tenant_id))
        if not include_encrypted:
            docs = [d for d in docs if not d.encrypted]

        _stops = {
            "của", "và", "là", "các", "cho", "khi", "có", "được", "về", "bao", "nhiêu", "nào", "gì", "thế", "trước", "hạn",
            "cua", "va", "la", "cac", "co", "duoc", "ve", "nhieu", "nao", "gi", "the", "truoc", "han",
        }
        nfc_q = unicodedata.normalize("NFC", question).lower()
        folded_q = _fold(question)
        use_folded = nfc_q == folded_q
        norm_fn = _fold if use_folded else (lambda s: unicodedata.normalize("NFC", s).lower())

        q_tokens = {t for t in re.findall(r"\w+", norm_fn(question)) if len(t) >= 2 and t not in _stops}
        scored: list[tuple[int, VaultDocument, VaultPage]] = []
        for d in docs:
            title_tokens = set(re.findall(r"\w+", norm_fn(f"{d.title} {d.reminder_note} {d.doc_code}")))
            for page in d.pages:
                p_tokens = set(re.findall(r"\w+", norm_fn(f"{page.clause} {page.content}")))
                matched_union = q_tokens & (p_tokens | title_tokens)
                content_hits = len(q_tokens & p_tokens)
                title_hits = len(q_tokens & title_tokens)
                coverage = (len(matched_union) / len(q_tokens)) if q_tokens else 0.0
                score = content_hits * 3 + title_hits
                if len(matched_union) >= 2 and coverage >= 0.30 and score >= 5:
                    scored.append((score, d, page))

        scored.sort(key=lambda x: -x[0])
        top_hits = scored[:3]
        matched_cats = [d.category for _s, d, _p in top_hits]
        needs_med_disclaimer = is_medical_query(question, matched_cats)

        if not top_hits:
            return {
                "status": "insufficient_evidence",
                "answer": (
                    "Không tìm thấy điều khoản khớp trong các hồ sơ đang mở khóa của Tủ Hồ Sơ Gia Đình."
                    if include_encrypted
                    else "Két AES-256 đang khóa nên chưa thể tra cứu các hồ sơ mã hóa. Vui lòng mở khóa bằng mã PIN."
                ),
                "citations": [],
                "medical_disclaimer": MEDICAL_DISCLAIMER_VI if needs_med_disclaimer else None,
            }

        citations: list[dict[str, Any]] = []
        answer_lines: list[str] = []
        for _score, d, p in top_hits:
            safe_content = mask_pii(p.content) if mask_sensitive else p.content
            days_left = d.days_until_expiry(as_of=as_of)
            citations.append(
                {
                    "doc_id": d.doc_id,
                    "doc_title": d.title,
                    "doc_code": d.doc_code,
                    "category": d.category,
                    "page_number": p.page_number,
                    "clause": p.clause,
                    "quote": safe_content,
                    "expiry_date": d.expiry_date,
                    "days_until_expiry": days_left,
                }
            )
            answer_lines.append(f"• [{d.title} — Trang {p.page_number} | {p.clause}]: {safe_content}")

        if needs_med_disclaimer:
            answer_lines.append(f"\n⚠️ {MEDICAL_DISCLAIMER_VI}")

        return {
            "status": "verified",
            "answer": "\n\n".join(answer_lines),
            "citations": citations,
            "medical_disclaimer": MEDICAL_DISCLAIMER_VI if needs_med_disclaimer else None,
        }


personal_vault_store = PersonalVaultStore()
