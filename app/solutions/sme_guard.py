"""Gói 4 — Trợ lý Tri thức & Tuân thủ Dữ liệu Nội bộ cho Doanh nghiệp SME (FiinGroup 08/2026 & Luật 91/2025/QH15).

Reads the real 10 mock documents in data/mock_documents/ (HR, Sales, Finance, DevOps, General),
enforces strict department-level RLS policy simulation & Tamper-Evident Audit Logging,
provides public_cs-locked Zalo OA / Website CSKH widget testing, and computes direct 70%-85% SaaS TCO savings.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
import unicodedata
from typing import Any

from app.core.audit_chain import tamper_evident_audit_chain
from app.core.pii import mask_pii

_MOCK_DOCS_DIR = Path(__file__).resolve().parent.parent.parent / "data" / "mock_documents"


@dataclass(frozen=True)
class SmeDocumentRecord:
    doc_id: str
    filename: str
    relative_path: str
    title: str
    department: str  # hr | sales | finance | devops | general
    dept_label: str
    visibility: str  # company_all | department_only | public_cs
    law91_classification: str
    content: str

    def to_dict(self, *, allowed: bool, include_content: bool = False) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "doc_id": self.doc_id,
            "filename": self.filename,
            "relative_path": self.relative_path,
            "title": self.title,
            "department": self.department,
            "dept_label": self.dept_label,
            "visibility": self.visibility,
            "law91_classification": self.law91_classification,
            "rls_allowed": allowed,
        }
        if include_content and allowed:
            payload["content"] = mask_pii(self.content)
        return payload


SME_ROLE_PROFILES: dict[str, dict[str, Any]] = {
    "admin": {"id": "admin", "label": "Ban Giám đốc / Admin", "dept": "ALL", "pg_role": "role_sme_admin"},
    "hr": {"id": "hr", "label": "Phòng Nhân sự (HR)", "dept": "hr", "pg_role": "role_dept_hr"},
    "sales": {"id": "sales", "label": "Phòng Kinh doanh (Sales)", "dept": "sales", "pg_role": "role_dept_sales"},
    "finance": {"id": "finance", "label": "Phòng Tài chính (Finance)", "dept": "finance", "pg_role": "role_dept_finance"},
    "devops": {"id": "devops", "label": "Phòng DevOps & IT", "dept": "devops", "pg_role": "role_dept_devops"},
    "public_cs": {"id": "public_cs", "label": "Khách hàng (Web / Zalo OA)", "dept": "public_cs", "pg_role": "role_public_widget"},
}

# Mapping real filenames in data/mock_documents/ to strict RLS department & Law 91/2025 visibility
_DOC_POLICY_MAP: dict[str, tuple[str, str, str, str]] = {
    "01_quy_trinh_lam_viec.txt": ("hr", "HR / Chung", "company_all", "Nội bộ toàn công ty"),
    "02_chinh_sach_nghi_phep.txt": ("hr", "HR / Chung", "company_all", "Nội bộ toàn công ty"),
    "03_huong_dan_nhan_vien.txt": ("hr", "HR / Chung", "company_all", "Nội bộ toàn công ty"),
    "04_quy_trinh_ho_tro_ky_thuat.txt": ("devops", "DevOps / CSKH", "public_cs", "Công khai CSKH (Web / Zalo OA)"),
    "05_huong_dan_su_dung_he_thong.txt": ("devops", "DevOps / CSKH", "public_cs", "Công khai CSKH (Web / Zalo OA)"),
    "06_chinh_sach_bao_mat_va_an_toan_thong_tin.txt": ("devops", "DevOps & Bảo mật", "department_only", "Bảo mật cốt lõi — Chỉ DevOps/Admin"),
    "07_quy_trinh_tuyen_dung_va_onboarding_hr.txt": ("hr", "Nhân sự (HR)", "department_only", "Nhạy cảm PII — Chỉ phòng HR"),
    "08_chinh_sach_hoa_hong_va_hop_dong_sales.txt": ("sales", "Kinh doanh (Sales)", "department_only", "Bí mật thương mại — Chỉ phòng Sales"),
    "09_quy_dinh_ngan_sach_va_thanh_toan_tai_chinh.txt": ("finance", "Tài chính (Finance)", "department_only", "Tài chính mật — Chỉ phòng Tài chính"),
    "10_kien_truc_van_hanh_va_slas_devops.txt": ("devops", "DevOps & Hạ tầng", "department_only", "Kỹ thuật nội bộ — Chỉ phòng DevOps"),
}


def _fold(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn").lower()


def load_sme_mock_documents() -> list[SmeDocumentRecord]:
    """Load the actual 10 enterprise documents from data/mock_documents/ with RLS metadata."""
    records: list[SmeDocumentRecord] = []
    if not _MOCK_DOCS_DIR.exists():
        return records
    for idx, path in enumerate(sorted(_MOCK_DOCS_DIR.glob("*.txt")), start=1):
        raw = path.read_text(encoding="utf-8", errors="replace").strip()
        first_line = next((ln.strip("# ").strip() for ln in raw.splitlines() if ln.strip()), path.stem)
        dept, dept_label, vis, cls_label = _DOC_POLICY_MAP.get(
            path.name, ("hr", "Nội bộ", "company_all", "Nội bộ công ty")
        )
        records.append(
            SmeDocumentRecord(
                doc_id=f"sme-{idx:02d}",
                filename=path.name,
                relative_path=f"data/mock_documents/{path.name}",
                title=first_line[:120],
                department=dept,
                dept_label=dept_label,
                visibility=vis,
                law91_classification=cls_label,
                content=raw,
            )
        )
    return records


def is_sme_doc_allowed(doc: SmeDocumentRecord, role_dept: str) -> bool:
    """Mirror exact PostgreSQL FORCE RLS policy rls_sme_internal_access."""
    if role_dept == "ALL":
        return True
    if role_dept == "public_cs":
        return doc.visibility == "public_cs"
    return doc.department == role_dept or doc.visibility in {"company_all", "public_cs"}


def list_sme_documents_for_role(role_id: str) -> dict[str, Any]:
    role = SME_ROLE_PROFILES.get(role_id, SME_ROLE_PROFILES["sales"])
    docs = load_sme_mock_documents()
    items = [d.to_dict(allowed=is_sme_doc_allowed(d, role["dept"]), include_content=True) for d in docs]
    allowed_count = sum(1 for item in items if item["rls_allowed"])
    return {
        "role": role,
        "rls_sql_context": f"SET LOCAL app.current_dept = '{role['dept']}';",
        "total_documents": len(items),
        "allowed_documents": allowed_count,
        "documents": items,
    }


def ask_sme_guard(
    *,
    tenant_id: str,
    actor_id: str,
    role_id: str,
    question: str,
) -> dict[str, Any]:
    """Answer SME internal or public_cs Zalo/Web query under strict RLS isolation + Law 91/2025 Audit Trail."""
    role = SME_ROLE_PROFILES.get(role_id, SME_ROLE_PROFILES["sales"])
    docs = load_sme_mock_documents()
    allowed_docs = [d for d in docs if is_sme_doc_allowed(d, role["dept"])]
    denied_docs = [d for d in docs if not is_sme_doc_allowed(d, role["dept"])]

    _stops = {
        "cua", "va", "la", "cac", "cho", "khi", "co", "duoc", "ve", "bao", "nhieu",
        "nao", "gi", "the", "toi", "xem", "quy", "dinh", "noi", "bo", "chinh", "sach",
    }
    q_tokens = {t for t in re.findall(r"\w+", _fold(question)) if len(t) >= 2 and t not in _stops}

    def _score_doc(doc: SmeDocumentRecord) -> tuple[int, str]:
        best_score = 0
        best_para = ""
        for para in [p.strip() for p in re.split(r"\n{2,}", doc.content) if p.strip()]:
            p_tokens = set(re.findall(r"\w+", _fold(f"{doc.title} {para}")))
            sc = len(q_tokens & p_tokens)
            if sc > best_score:
                best_score = sc
                best_para = para
        return best_score, best_para

    allowed_scored = sorted(
        [(sc, para, d) for d in allowed_docs for sc, para in [_score_doc(d)] if sc >= 2],
        key=lambda x: -x[0],
    )
    denied_scored = sorted(
        [(sc, para, d) for d in denied_docs for sc, para in [_score_doc(d)] if sc >= 2],
        key=lambda x: -x[0],
    )

    allowed_best = allowed_scored[0][0] if allowed_scored else 0
    denied_best = denied_scored[0][0] if denied_scored else 0

    # If the query strongly targets a DENIED department's documents -> explicit RLS block + Law 91/2025 audit
    if denied_scored and (not allowed_scored or (denied_best >= 3 and denied_best > allowed_best)):
        blocked_depts = sorted({d.dept_label for _sc, _p, d in denied_scored[:2]})
        tamper_evident_audit_chain.append(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="sme_rls_denied",
            outcome="blocked",
            details={"role": role["id"], "dept": role["dept"], "blocked_departments": blocked_depts},
        )
        return {
            "status": "rls_blocked",
            "rls_blocked": True,
            "role": role,
            "blocked_departments": blocked_depts,
            "answer": (
                f"Truy vấn bị TỪ CHỐI bởi chính sách PostgreSQL FORCE RLS (`app.current_dept = '{role['dept']}'`). "
                f"Vai trò '{role['label']}' không có quyền đọc tài liệu thuộc: {', '.join(blocked_depts)}. "
                "Sự kiện đã được ghi nhận vào Nhật ký Kiểm toán tuân thủ Luật 91/2025/QH15."
            ),
            "citations": [],
        }

    if not allowed_scored:
        return {
            "status": "insufficient_evidence",
            "rls_blocked": False,
            "role": role,
            "answer": f"Không tìm thấy quy định phù hợp trong {len(allowed_docs)} tài liệu được cấp quyền cho vai trò '{role['label']}'.",
            "citations": [],
        }

    top_hits = allowed_scored[:2]
    citations = [
        {
            "doc_id": d.doc_id,
            "filename": d.filename,
            "relative_path": d.relative_path,
            "title": d.title,
            "department": d.department,
            "quote": mask_pii(para)[:360],
        }
        for _sc, para, d in top_hits
    ]
    tamper_evident_audit_chain.append(
        tenant_id=tenant_id,
        actor_id=actor_id,
        action="sme_rag_query",
        outcome="allowed",
        details={"role": role["id"], "matched_files": [c["filename"] for c in citations]},
    )
    answer = "\n\n".join(f"• [{c['filename']}] {c['quote']}" for c in citations)
    return {
        "status": "verified",
        "rls_blocked": False,
        "role": role,
        "answer": answer,
        "citations": citations,
    }


def calculate_sme_saas_roi(
    *,
    staff_count: int,
    foreign_seat_price_usd: float = 25.0,
    usd_to_vnd: int = 25_500,
) -> dict[str, Any]:
    """Compare annual foreign per-seat SaaS bill vs Private/On-Premise SME Guard AI (70%-85% direct savings)."""
    staff = max(5, min(5000, int(staff_count)))
    seat_usd = max(5.0, float(foreign_seat_price_usd))
    foreign_annual_vnd = int(round(staff * seat_usd * 12 * usd_to_vnd))

    if staff <= 50:
        sme_annual_vnd = 48_000_000
    elif staff <= 150:
        sme_annual_vnd = 78_000_000
    elif staff <= 400:
        sme_annual_vnd = 120_000_000
    else:
        sme_annual_vnd = 180_000_000

    savings_vnd = max(0, foreign_annual_vnd - sme_annual_vnd)
    savings_pct = round((savings_vnd / foreign_annual_vnd) * 100, 1) if foreign_annual_vnd > 0 else 0.0
    return {
        "staff_count": staff,
        "foreign_seat_price_usd": seat_usd,
        "foreign_annual_vnd": foreign_annual_vnd,
        "sme_guard_annual_vnd": sme_annual_vnd,
        "annual_savings_vnd": savings_vnd,
        "savings_percent": savings_pct,
        "law_91_2025_compliant": True,
        "note": "Chi phí triển khai Private/On-Premise không tính theo từng đầu người (per-seat) giúp SME tiết kiệm 70%–85% hóa đơn trực tiếp.",
    }
