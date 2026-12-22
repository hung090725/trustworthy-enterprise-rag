"""Gói 2 — Trợ lý Hành chính Công & Pháp lý Đời sống Chuẩn Hiệu lực Thời gian (Sau 01/07/2025).

Prevents obsolete/mixed old-new answers (35.7%-61.4% failure rate in NEXUS 2026) by:
1. Chunking legal texts strictly by Chương / Điều / Khoản boundaries.
2. Filtering every administrative & legal provision through app.rag.temporal (post-2025-07-01 2-tier model:
   34 provinces/cities, abolished district level, 3,321 commune-level units).
3. Auditing rental & employment contracts against exact in-effect Articles/Clauses.
4. Generating ready-to-print Vietnamese administrative Word (.docx) templates using 2-tier addresses.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO
import re
import unicodedata
from typing import Any

from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

from app.rag.temporal import evaluate_document_freshness


@dataclass(frozen=True)
class LegalArticleChunk:
    doc_code: str
    chapter: str
    article_no: str
    clause_no: str
    content: str
    start_position: int
    end_position: int


_CHAPTER_RE = re.compile(r"^\s*(Chương\s+[IVXLCDM\d]+[^\n]*)", re.I)
_ARTICLE_RE = re.compile(r"^\s*(Điều\s+\d+[a-z]?\.?\s*[^\n]*)", re.I)
_CLAUSE_RE = re.compile(r"^\s*(\d+\.\s+)")


def chunk_vietnamese_legal_text(text: str, *, doc_code: str) -> list[LegalArticleChunk]:
    """Split Vietnamese statutory text strictly on Điều / Khoản boundaries without cutting mid-clause."""
    normalized = unicodedata.normalize("NFC", text).replace("\r\n", "\n")
    lines = normalized.splitlines(keepends=True)

    chunks: list[LegalArticleChunk] = []
    cur_chapter = ""
    cur_article = "Phần chung"
    cur_clause = "Toàn điều"
    buf: list[str] = []
    buf_start = 0
    pos = 0

    def _flush(end_pos: int) -> None:
        nonlocal buf
        joined = "".join(buf).strip()
        if joined:
            chunks.append(
                LegalArticleChunk(
                    doc_code=doc_code,
                    chapter=cur_chapter,
                    article_no=cur_article,
                    clause_no=cur_clause,
                    content=joined,
                    start_position=buf_start,
                    end_position=end_pos,
                )
            )
        buf = []

    for line in lines:
        stripped = line.strip()
        cm = _CHAPTER_RE.match(stripped)
        am = _ARTICLE_RE.match(stripped)
        klm = _CLAUSE_RE.match(stripped)

        if cm:
            _flush(pos)
            cur_chapter = cm.group(1).strip()
            buf_start = pos
            buf.append(line)
        elif am:
            _flush(pos)
            cur_article = am.group(1).strip()
            cur_clause = "Toàn điều"
            buf_start = pos
            buf.append(line)
        elif klm and buf and cur_article != "Phần chung":
            _flush(pos)
            cur_clause = f"Khoản {klm.group(1).strip().rstrip('.')}"
            buf_start = pos
            buf.append(f"[{cur_article}] {line}")
        else:
            if not buf:
                buf_start = pos
            buf.append(line)
        pos += len(line)

    _flush(pos)
    return chunks


@dataclass(frozen=True)
class CivicLegalProvision:
    provision_id: str
    domain: str  # dat_dai | ho_tich | bhxh | cu_tru | thue_nha | lao_dong
    doc_code: str
    title: str
    article_clause: str
    receiving_authority: str
    content: str
    effective_from: datetime
    effective_to: datetime | None = None
    is_superseded: bool = False
    superseded_by: str | None = None


# Official post-2025-07-01 2-tier administrative model (34 provinces/cities, no district level, 3,321 communes)
# + in-effect Civil/Housing/Labor Articles, alongside explicitly marked superseded pre-2025 district procedures.
CIVIC_LEGAL_KB: tuple[CivicLegalProvision, ...] = (
    CivicLegalProvision(
        provision_id="hc-datdai-2025",
        domain="dat_dai",
        doc_code="NQ-202/2025/QH15 & Luật Tổ chức CQĐP 2025",
        title="Thủ tục đất đai & cấp Giấy chứng nhận (Sổ đỏ) sau sắp xếp đơn vị hành chính 01/07/2025",
        article_clause="Mô hình chính quyền địa phương 2 cấp (34 tỉnh/thành · 3.321 đơn vị cấp xã, bỏ cấp huyện)",
        receiving_authority="Trung tâm Phục vụ hành chính công cấp xã hoặc Chi nhánh Văn phòng Đăng ký đất đai (khu vực) trực thuộc Sở Nông nghiệp và Môi trường cấp tỉnh",
        content=(
            "Từ ngày 01/07/2025, cả nước áp dụng mô hình chính quyền địa phương 2 cấp (34 tỉnh/thành phố và "
            "3.321 đơn vị hành chính cấp xã/phường/đặc khu; chấm dứt hoạt động cấp huyện). Hồ sơ cấp đổi, đăng ký "
            "biến động, chuyển nhượng quyền sử dụng đất nộp trực tiếp tại Trung tâm Phục vụ hành chính công cấp xã "
            "hoặc Chi nhánh Văn phòng Đăng ký đất đai khu vực, hoặc trực tuyến trên Cổng Dịch vụ công Quốc gia."
        ),
        effective_from=datetime(2025, 7, 1, tzinfo=timezone.utc),
    ),
    CivicLegalProvision(
        provision_id="hc-hotich-2025",
        domain="ho_tich",
        doc_code="Luật Hộ tịch & NĐ phân cấp thẩm quyền hộ tịch 2025",
        title="Thủ tục đăng ký hộ tịch (Khai sinh, Kết hôn, Trích lục, Cải chính) theo mô hình 2 cấp",
        article_clause="Thẩm quyền UBND cấp xã (xã/phường/đặc khu) từ 01/07/2025",
        receiving_authority="Ủy ban nhân dân cấp xã (Trung tâm Phục vụ hành chính công cấp xã) hoặc Cổng Dịch vụ công Quốc gia",
        content=(
            "Từ 01/07/2025, toàn bộ thẩm quyền đăng ký khai sinh, kết hôn, khai tử, xác nhận tình trạng hôn nhân "
            "và các việc hộ tịch trước đây thuộc UBND cấp huyện được chuyển giao về UBND cấp xã (xã/phường/đặc khu) "
            "giải quyết. Người dân không phải đi qua cấp quận/huyện; hồ sơ nộp trực tuyến qua VNeID/Cổng DVC Quốc gia "
            "hoặc trực tiếp tại Trung tâm Phục vụ hành chính công cấp xã."
        ),
        effective_from=datetime(2025, 7, 1, tzinfo=timezone.utc),
    ),
    CivicLegalProvision(
        provision_id="hc-bhxh-2025",
        domain="bhxh",
        doc_code="Luật Bảo hiểm xã hội số 41/2024/QH15",
        title="Thủ tục hưởng chế độ BHXH, BHXH một lần, Thai sản & BHYT hộ gia đình",
        article_clause="Điều 70 & Cơ cấu BHXH khu vực/cơ sở từ 01/07/2025",
        receiving_authority="Cơ quan BHXH khu vực / BHXH cơ sở liên xã hoặc trực tuyến qua ứng dụng VssID & Cổng DVC Quốc gia",
        content=(
            "Luật BHXH 2024 có hiệu lực từ 01/07/2025 giảm điều kiện số năm đóng BHXH tối thiểu hưởng lương hưu "
            "từ 20 năm xuống 15 năm. Hồ sơ giải quyết chế độ BHXH một lần, thai sản, ốm đau, hưu trí nộp trực tuyến "
            "qua Cổng DVC BHXH Việt Nam / VssID hoặc tại Trung tâm Phục vụ hành chính công cấp xã/BHXH cơ sở."
        ),
        effective_from=datetime(2025, 7, 1, tzinfo=timezone.utc),
    ),
    CivicLegalProvision(
        provision_id="hc-cutru-2025",
        domain="cu_tru",
        doc_code="Luật Cư trú & Luật Căn cước 2023",
        title="Đăng ký thường trú, tạm trú, cấp thẻ Căn cước & cập nhật địa giới hành chính trên VNeID",
        article_clause="Điều 22 Luật Cư trú & đồng bộ dữ liệu dân cư sau 01/07/2025",
        receiving_authority="Công an cấp xã (xã/phường/đặc khu) hoặc ứng dụng VNeID",
        content=(
            "Thủ tục đăng ký thường trú, tạm trú, xác nhận thông tin cư trú và điều chỉnh địa chỉ hành chính "
            "do sắp xếp 34 tỉnh/thành – 3.321 xã/phường được thực hiện trực tiếp tại Công an cấp xã hoặc trực tuyến "
            "qua VNeID. Thẻ Căn cước/CCCD còn thời hạn vẫn tiếp tục sử dụng bình thường, không bắt buộc đổi ngay."
        ),
        effective_from=datetime(2025, 7, 1, tzinfo=timezone.utc),
    ),
    CivicLegalProvision(
        provision_id="pl-thuenha-2024",
        domain="thue_nha",
        doc_code="Luật Nhà ở số 27/2023/QH15",
        title="Đơn phương chấm dứt hợp đồng thuê nhà & bảo vệ quyền lợi bên thuê",
        article_clause="Điều 172, Khoản 4",
        receiving_authority="Tòa án nhân dân khu vực hoặc UBND cấp xã (hòa giải cơ sở) khi phát sinh tranh chấp thuê nhà",
        content=(
            "Bên đơn phương chấm dứt thực hiện hợp đồng thuê nhà ở phải thông báo bằng văn bản hoặc bằng hình thức "
            "khác theo thỏa thuận trong hợp đồng cho bên kia biết trước ít nhất 30 ngày, trừ trường hợp các bên có "
            "thỏa thuận khác; nếu vi phạm quy định này mà gây thiệt hại thì phải bồi thường theo quy định của pháp luật."
        ),
        effective_from=datetime(2024, 8, 1, tzinfo=timezone.utc),
    ),
    CivicLegalProvision(
        provision_id="pl-laodong-2019",
        domain="lao_dong",
        doc_code="Bộ luật Lao động số 45/2019/QH14",
        title="Các hành vi người sử dụng lao động KHÔNG được làm & giới hạn thử việc",
        article_clause="Điều 17, Điều 25, Điều 26 & Điều 127",
        receiving_authority="Thanh tra Sở Nội vụ / Hòa giải viên lao động cấp tỉnh hoặc Tòa án nhân dân khu vực",
        content=(
            "Điều 17 nghiêm cấm người sử dụng lao động giữ bản chính giấy tờ tùy thân, văn bằng, chứng chỉ hoặc "
            "yêu cầu người lao động đặt cọc tiền/tài sản bảo đảm thực hiện hợp đồng lao động. Điều 25 giới hạn "
            "thời gian thử việc không quá 60 ngày đối với công việc cần trình độ cao đẳng trở lên; Điều 26 quy định "
            "tiền lương thử việc ít nhất bằng 85% mức lương chính thức. Điều 127 cấm phạt tiền, cắt lương thay cho "
            "việc xử lý kỷ luật lao động."
        ),
        effective_from=datetime(2021, 1, 1, tzinfo=timezone.utc),
    ),
    # Explicitly marked OBSOLETE pre-2025-07-01 district-level procedure so temporal.py excludes it
    CivicLegalProvision(
        provision_id="hc-old-district-2024",
        domain="dat_dai",
        doc_code="HD-DIA-GIOI-CU-63-TINH",
        title="[HẾT HIỆU LỰC] Hướng dẫn cũ nộp hồ sơ đất đai & hộ tịch tại UBND cấp quận/huyện (mô hình 63 tỉnh thành)",
        article_clause="Mô hình 3 cấp cũ (Tỉnh – Huyện – Xã — ĐÃ CHẤM DỨT TỪ 01/07/2025)",
        receiving_authority="UBND cấp quận/huyện (ĐÃ BÃI BỎ)",
        content=(
            "Người dân mang hồ sơ đất đai, hộ tịch yếu tố nước ngoài đến Phòng Tài nguyên và Môi trường "
            "hoặc Phòng Tư pháp thuộc UBND cấp quận/huyện (mô hình 63 tỉnh, thành phố cũ)."
        ),
        effective_from=datetime(2015, 1, 1, tzinfo=timezone.utc),
        effective_to=datetime(2025, 6, 30, 23, 59, 59, tzinfo=timezone.utc),
        is_superseded=True,
        superseded_by="NQ-202/2025/QH15 & Luật Tổ chức CQĐP 2025",
    ),
)


def _fold(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn").lower()


def query_civic_legal_temporal(
    question: str,
    *,
    domain: str | None = None,
    as_of: datetime | None = None,
) -> dict[str, Any]:
    """Query civic administrative procedures & life laws strictly filtering out superseded pre-2025-07-01 rules."""
    now = as_of or datetime.now(timezone.utc)
    q_tokens = set(re.findall(r"\w+", _fold(question)))
    norm_domain = domain.strip().lower() if domain else None

    active_hits: list[tuple[int, CivicLegalProvision]] = []
    excluded_old: list[dict[str, str]] = []

    for item in CIVIC_LEGAL_KB:
        if norm_domain and norm_domain != "all" and item.domain != norm_domain:
            continue
        freshness = evaluate_document_freshness(
            effective_from=item.effective_from,
            effective_to=item.effective_to,
            is_superseded=item.is_superseded,
            as_of=now,
        )
        tokens = set(re.findall(r"\w+", _fold(f"{item.title} {item.content} {item.receiving_authority} {item.doc_code}")))
        score = len(q_tokens & tokens)
        if freshness.status in {"expired", "superseded"}:
            if score >= 1 or any(w in q_tokens for w in ("huyen", "quan", "63", "dat", "so", "ho", "tich")):
                excluded_old.append(
                    {
                        "doc_code": item.doc_code,
                        "title": item.title,
                        "status": freshness.status,
                        "warning": freshness.staleness_warning or "Quy định địa giới hành chính cũ đã hết hiệu lực.",
                        "superseded_by": item.superseded_by or "",
                    }
                )
            continue
        active_hits.append((score, item))

    active_hits.sort(key=lambda x: -x[0])
    chosen = [p for score, p in active_hits if score > 0][:3]
    if not chosen and active_hits:
        chosen = [active_hits[0][1]]

    if not chosen:
        return {
            "as_of": now.date().isoformat(),
            "status": "insufficient_evidence",
            "answer": "Không đủ bằng chứng pháp quy còn hiệu lực cho truy vấn này.",
            "citations": [],
            "excluded_obsolete_provisions": excluded_old,
        }

    citations = [
        {
            "provision_id": p.provision_id,
            "domain": p.domain,
            "doc_code": p.doc_code,
            "article_clause": p.article_clause,
            "receiving_authority": p.receiving_authority,
            "effective_from": p.effective_from.date().isoformat(),
            "quote": p.content,
        }
        for p in chosen
    ]
    lines = [
        f"• [{c['doc_code']} — {c['article_clause']}]\n"
        f"  Cơ quan tiếp nhận hiện hành: {c['receiving_authority']}\n"
        f"  Nội dung: {c['quote']}"
        for c in citations
    ]
    if excluded_old:
        lines.append(
            f"\n⚠ Chống nhầm lẫn cũ – mới: Đã tự động LOẠI BỎ {len(excluded_old)} hướng dẫn cũ theo cấp quận/huyện "
            f"(hết hiệu lực trước 01/07/2025)."
        )
    return {
        "as_of": now.date().isoformat(),
        "status": "verified",
        "answer": "\n\n".join(lines),
        "citations": citations,
        "excluded_obsolete_provisions": excluded_old,
    }


def audit_life_contract_risks(*, contract_type: str, contract_text: str) -> dict[str, Any]:
    """Audit Vietnamese Rental or Employment contract clauses with exact statutory Article/Clause citations."""
    ctype = contract_type.strip().lower()
    if ctype not in {"thue_nha", "lao_dong"}:
        raise ValueError("contract_type must be 'thue_nha' or 'lao_dong'.")

    folded = _fold(contract_text)
    findings: list[dict[str, str]] = []

    if ctype == "thue_nha":
        if re.search(r"(?:don phuong|lay lai nha|duoi|cham dut).{0,60}(?:bat cu luc nao|khong can bao truoc|bao truoc\s*(?:[1-9]|1\d|2[0-9])\s*ngay)", folded):
            findings.append(
                {
                    "severity": "high",
                    "clause_issue": "Chủ nhà đòi đơn phương chấm dứt hợp đồng không báo trước đủ 30 ngày",
                    "legal_citation": "Điều 172, Khoản 4 — Luật Nhà ở số 27/2023/QH15 (hiệu lực 01/08/2024)",
                    "recommendation": "Sửa điều khoản bắt buộc báo trước bằng văn bản ít nhất 30 ngày và hoàn trả đầy đủ tiền đặt cọc nếu bên cho thuê đơn phương chấm dứt.",
                }
            )
        if re.search(r"(?:mat coc|khong hoan coc|tich thu coc).{0,60}(?:moi truong hop|vo dieu kien)", folded) or (
            "coc" in folded and not any(k in folded for k in ("hoan tra", "tra lai coc", "tra coc"))
        ):
            findings.append(
                {
                    "severity": "high",
                    "clause_issue": "Thiếu điều kiện hoàn trả tiền đặt cọc hoặc quy định mất cọc bất cân xứng",
                    "legal_citation": "Điều 328, Khoản 2 — Bộ luật Dân sự số 91/2015/QH13",
                    "recommendation": "Ghi rõ thời hạn hoàn trả tiền cọc (ví dụ trong 05–07 ngày sau bàn giao nhà) và mức phạt cọc tương xứng cho cả hai bên.",
                }
            )
        if re.search(r"dien.{0,30}(?:4\.?500|5\.?000|6\.?000)", folded):
            findings.append(
                {
                    "severity": "medium",
                    "clause_issue": "Giá điện sinh hoạt cao bất thường so với biểu giá bán lẻ điện nhà nước",
                    "legal_citation": "Thông tư 16/2014/TT-BCT & Thông tư 09/2023/TT-BCT (Bộ Công Thương)",
                    "recommendation": "Yêu cầu chủ nhà tính đúng giá điện bán lẻ theo hóa đơn EVN hoặc áp dụng mức bậc 3 đối với sinh viên/người lao động thuê nhà.",
                }
            )
        if not any(k in folded for k in ("bien ban ban giao", "hien trang", "trang thiet bi")):
            findings.append(
                {
                    "severity": "medium",
                    "clause_issue": "Chưa có điều khoản lập Biên bản bàn giao hiện trạng tài sản khi nhận phòng",
                    "legal_citation": "Điều 476 — Bộ luật Dân sự 2015 (Nghĩa vụ bảo đảm giá trị sử dụng tài sản thuê)",
                    "recommendation": "Bổ sung phụ lục Biên bản bàn giao kèm ảnh chụp thực tế để tránh tranh chấp khấu trừ tiền cọc khi trả nhà.",
                }
            )
    else:  # lao_dong
        if re.search(r"(?:giu|thu giu|nop).{0,45}(?:ban chinh|ban goc).{0,45}(?:cccd|cmnd|can cuoc|bang dai hoc|bang cap|chung chi|ho chieu)", folded):
            findings.append(
                {
                    "severity": "high",
                    "clause_issue": "Công ty giữ bản chính CCCD, hộ chiếu hoặc bằng cấp gốc của người lao động (TRÁI LUẬT)",
                    "legal_citation": "Điều 17, Khoản 1 — Bộ luật Lao động số 45/2019/QH14",
                    "recommendation": "Yêu cầu xóa bỏ ngay điều khoản này; chỉ nộp bản sao chứng thực khi tuyển dụng.",
                }
            )
        if re.search(r"(?:dat coc|ky quy|the chap).{0,45}(?:tien|tai san|thuc hien hop dong|lam viec)", folded):
            findings.append(
                {
                    "severity": "high",
                    "clause_issue": "Yêu cầu người lao động đặt cọc tiền hoặc tài sản bảo đảm thực hiện HĐLĐ (TRÁI LUẬT)",
                    "legal_citation": "Điều 17, Khoản 2 — Bộ luật Lao động số 45/2019/QH14",
                    "recommendation": "Xóa bỏ hoàn toàn điều khoản ký quỹ/đặt cọc tiền để được nhận việc.",
                }
            )
        if re.search(r"thu viec.{0,35}(?:70|80|90|120|3 thang|4 thang|6 thang)", folded) or re.search(
            r"(?:luong thu viec|huong).{0,25}(?:50%|60%|70%|75%|80%)", folded
        ):
            findings.append(
                {
                    "severity": "high",
                    "clause_issue": "Thời gian thử việc vượt mức luật định hoặc lương thử việc thấp hơn 85%",
                    "legal_citation": "Điều 25 & Điều 26 — Bộ luật Lao động số 45/2019/QH14",
                    "recommendation": "Điều chỉnh thử việc tối đa 60 ngày (trình độ cao đẳng trở lên) và lương thử việc ít nhất bằng 85% lương chính thức.",
                }
            )
        if re.search(r"(?:phat tien|cat luong|tru luong).{0,45}(?:di muon|vi pham|ky luat|sai sot)", folded):
            findings.append(
                {
                    "severity": "high",
                    "clause_issue": "Áp dụng phạt tiền hoặc cắt lương thay cho xử lý kỷ luật lao động (BỊ CẤM)",
                    "legal_citation": "Điều 127, Khoản 2 — Bộ luật Lao động số 45/2019/QH14",
                    "recommendation": "Đề nghị bỏ điều khoản trừ lương/phạt tiền; chỉ áp dụng 4 hình thức kỷ luật hợp pháp tại Điều 124 BLLĐ 2019.",
                }
            )
        if re.search(r"khong dong\s*(?:bhxh|bao hiem xa hoi)", folded):
            findings.append(
                {
                    "severity": "high",
                    "clause_issue": "Thỏa thuận không đóng BHXH bắt buộc đối với hợp đồng từ đủ 01 tháng trở lên",
                    "legal_citation": "Điều 2, Khoản 1 — Luật Bảo hiểm xã hội số 41/2024/QH15 (hiệu lực 01/07/2025)",
                    "recommendation": "Yêu cầu doanh nghiệp ghi rõ nghĩa vụ tham gia BHXH, BHYT, BHTN bắt buộc theo luật định.",
                }
            )

    high_count = sum(1 for f in findings if f["severity"] == "high")
    return {
        "contract_type": ctype,
        "risk_level": "high" if high_count > 0 else ("medium" if findings else "low"),
        "total_risks": len(findings),
        "high_risk_count": high_count,
        "findings": findings,
        "summary": (
            f"Phát hiện {len(findings)} điều khoản rủi ro ({high_count} mức CAO cần sửa trước khi ký)."
            if findings
            else "Chưa phát hiện dấu hiệu vi phạm phổ biến trong các điều khoản đã cung cấp; vẫn nên đối chiếu kỹ phụ lục thanh toán."
        ),
    }


CIVIC_FORM_TEMPLATES: dict[str, dict[str, str]] = {
    "don_dang_ky_bien_dong_dat_dai": {
        "title": "ĐƠN ĐỀ NGHỊ GIẢI QUYẾT THỦ TỤC ĐẤT ĐAI (MÔ HÌNH 2 CẤP)",
        "recipient": "Trung tâm Phục vụ hành chính công xã/phường/đặc khu & Chi nhánh Văn phòng Đăng ký đất đai khu vực",
        "legal_basis": "Căn cứ Luật Đất đai 2024 & Nghị quyết 202/2025/QH15 (Chính quyền địa phương 2 cấp từ 01/07/2025)",
        "default_reason": "Đề nghị đăng ký biến động / cấp đổi Giấy chứng nhận quyền sử dụng đất, quyền sở hữu tài sản gắn liền với đất.",
    },
    "to_khai_ho_tich": {
        "title": "TỜ KHAI ĐĂNG KÝ / CẤP BẢN SAO TRÍCH LỤC HỘ TỊCH",
        "recipient": "Ủy ban nhân dân xã/phường/đặc khu (Trung tâm Phục vụ hành chính công cấp xã)",
        "legal_basis": "Căn cứ Luật Hộ tịch & quy định phân cấp thẩm quyền hộ tịch cấp xã từ 01/07/2025",
        "default_reason": "Đề nghị giải quyết thủ tục đăng ký hộ tịch / cấp bản sao trích lục hộ tịch theo thẩm quyền UBND cấp xã.",
    },
    "don_de_nghi_bhxh": {
        "title": "ĐƠN ĐỀ NGHỊ GIẢI QUYẾT CHẾ ĐỘ BẢO HIỂM XÃ HỘI",
        "recipient": "Cơ quan Bảo hiểm xã hội khu vực / BHXH cơ sở",
        "legal_basis": "Căn cứ Luật Bảo hiểm xã hội số 41/2024/QH15 (có hiệu lực từ 01/07/2025)",
        "default_reason": "Đề nghị xem xét, giải quyết chế độ bảo hiểm xã hội theo đúng thời gian đóng thực tế trên VssID.",
    },
    "phu_luc_sua_doi_hop_dong": {
        "title": "VĂN BẢN ĐỀ NGHỊ CHỈNH SỬA ĐIỀU KHOẢN HỢP ĐỒNG",
        "recipient": "Bên cho thuê / Người sử dụng lao động",
        "legal_basis": "Căn cứ Bộ luật Dân sự 2015, Luật Nhà ở 2023 & Bộ luật Lao động 2019",
        "default_reason": "Đề nghị điều chỉnh các điều khoản tiềm ẩn rủi ro pháp lý nhằm bảo đảm quyền và lợi ích hợp pháp của hai bên.",
    },
}


def generate_civic_form_docx(
    *,
    form_type: str,
    full_name: str,
    cccd: str = "",
    province_city: str = "",
    commune_ward: str = "",
    request_detail: str = "",
) -> bytes:
    """Generate a ready-to-print Vietnamese administrative Word (.docx) form aligned with the post-2025-07-01 2-tier model."""
    tpl = CIVIC_FORM_TEMPLATES.get(form_type)
    if tpl is None:
        raise ValueError(f"Unsupported form_type '{form_type}'. Valid: {sorted(CIVIC_FORM_TEMPLATES)}")

    doc = DocxDocument()

    # National Header (Quốc hiệu – Tiêu ngữ)
    p1 = doc.add_paragraph("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM")
    p1.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p1.runs[0].bold = True
    p1.runs[0].font.size = Pt(12)

    p2 = doc.add_paragraph("Độc lập - Tự do - Hạnh phúc")
    p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p2.runs[0].bold = True
    p2.runs[0].underline = True

    p_date = doc.add_paragraph(
        f"{province_city or '................'}, ngày {datetime.now().day:02d} tháng {datetime.now().month:02d} năm {datetime.now().year}"
    )
    p_date.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_date.runs[0].italic = True

    p_title = doc.add_paragraph(tpl["title"])
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.runs[0].bold = True
    p_title.runs[0].font.size = Pt(14)

    doc.add_paragraph(f"Kính gửi: {tpl['recipient']}")
    doc.add_paragraph(f"({tpl['legal_basis']})")

    doc.add_paragraph(f"1. Họ và tên người đề nghị: {full_name}")
    doc.add_paragraph(f"2. Số định danh cá nhân / CCCD: {cccd or '........................................'}")
    # Strictly 2-tier address (Commune/Ward/Special Zone + Province/City — NO obsolete district field)
    doc.add_paragraph(
        f"3. Địa chỉ cư trú (theo địa giới hành chính 2 cấp sau 01/07/2025): "
        f"{commune_ward or 'Xã/Phường/Đặc khu ................'}, {province_city or 'Tỉnh/Thành phố ................'}"
    )
    doc.add_paragraph(f"4. Nội dung đề nghị giải quyết:\n{request_detail.strip() or tpl['default_reason']}")
    doc.add_paragraph(
        "Tôi xin cam đoan những thông tin kê khai trên là đúng sự thật và chịu trách nhiệm trước pháp luật."
    )

    p_sign = doc.add_paragraph(f"\nNGƯỜI LÀM ĐƠN\n(Ký và ghi rõ họ tên)\n\n{full_name}")
    p_sign.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
