"""FastAPI routers for Gói 1 (Household Tax 2026) and Gói 2 (Civic Admin & Life Legal 2-Tier Model)."""

from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.core.exceptions import DocumentReadError
from app.core.security import AuthenticatedUser
from app.rag.service import resolve_request_user
from app.solutions.civic_legal import (
    CIVIC_FORM_TEMPLATES,
    audit_life_contract_risks,
    chunk_vietnamese_legal_text,
    generate_civic_form_docx,
    query_civic_legal_temporal,
)
from app.solutions.household_tax import (
    TAX_CATEGORIES,
    export_household_ledger_xlsx,
    extract_invoice_from_image_bytes,
    household_ledger_store,
    parse_invoice_from_text,
    query_tax_regulations_temporal,
)

router = APIRouter(prefix="/api/v1/solutions", tags=["Vietnam Applied AI Suites (Gói 1 & Gói 2)"])


# ==============================================================================
# GÓI 1 — TRỢ LÝ HỘ KINH DOANH & TIỂU THƯƠNG (KÊ KHAI THUẾ 2026 – HÓA ĐƠN – EXCEL)
# ==============================================================================


class HouseholdInvoiceTextRequest(BaseModel):
    raw_text: str = Field(..., min_length=4, max_length=4000)
    entry_type: str | None = Field(default=None, pattern="^(ban_hang|mua_hang)$")
    tax_category: str | None = Field(default=None)
    source_channel: str = Field(default="web_text", max_length=40)


class TemporalQuestionRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    as_of_date: str | None = Field(default=None, description="Optional YYYY-MM-DD date for temporal evaluation")


def _parse_as_of(as_of_date: str | None) -> datetime | None:
    if not as_of_date:
        return None
    try:
        d = datetime.strptime(as_of_date.strip(), "%Y-%m-%d")
        return d.replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise DocumentReadError("as_of_date must follow YYYY-MM-DD format.") from exc


@router.get("/household-tax/categories", summary="List Vietnam household tax rate sectors")
def list_household_tax_categories() -> dict[str, object]:
    return {"categories": TAX_CATEGORIES}


@router.post("/household-tax/invoices/text", summary="Record receipt/invoice from quick text or Zalo message")
def record_household_invoice_text(
    payload: HouseholdInvoiceTextRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    entry = parse_invoice_from_text(
        payload.raw_text,
        tenant_id=user.tenant_id,
        entry_type=payload.entry_type,
        tax_category=payload.tax_category,
        source_channel=payload.source_channel,
    )
    household_ledger_store.add_entry(entry)
    summary = household_ledger_store.summarize(user.tenant_id)
    return {
        "status": "recorded",
        "entry": entry.to_dict(),
        "total_revenue_vnd": summary["total_revenue_vnd"],
        "e_invoice_threshold_percent": summary["e_invoice_threshold_percent"],
        "requires_pos_e_invoice": summary["requires_pos_e_invoice"],
    }


@router.post("/household-tax/invoices/upload", summary="Upload/snap receipt image or PDF for Vision OCR & ledger entry")
async def upload_household_invoice_ocr(
    file: UploadFile = File(...),
    entry_type: str | None = Form(default=None),
    tax_category: str | None = Form(default=None),
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    raw_bytes = await file.read()
    filename = file.filename or "receipt.jpg"
    entry = extract_invoice_from_image_bytes(
        raw_bytes,
        filename,
        tenant_id=user.tenant_id,
        entry_type=entry_type,
        tax_category=tax_category,
        source_channel="camera_ocr",
    )
    household_ledger_store.add_entry(entry)
    summary = household_ledger_store.summarize(user.tenant_id)
    return {
        "status": "ocr_recorded",
        "entry": entry.to_dict(),
        "total_revenue_vnd": summary["total_revenue_vnd"],
        "e_invoice_threshold_percent": summary["e_invoice_threshold_percent"],
    }


@router.get("/household-tax/summary", summary="Get 2026 household revenue ledger, threshold status & filing deadlines")
def get_household_tax_summary(
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return household_ledger_store.summarize(user.tenant_id)


@router.post("/household-tax/ask", summary="Ask 2026 household tax rules strictly filtered by temporal validity")
def ask_household_tax_rules(
    payload: TemporalQuestionRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return query_tax_regulations_temporal(payload.question, as_of=_parse_as_of(payload.as_of_date))


@router.get("/household-tax/export-xlsx", summary="Export 3-sheet 2026 Revenue & Tax Declaration Book (.xlsx)")
def export_household_tax_excel(
    business_name: str = Query(default="Hộ Kinh Doanh Mẫu", max_length=120),
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> Response:
    xlsx_bytes = export_household_ledger_xlsx(user.tenant_id, business_name=business_name)
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="bang_ke_doanh_thu_hkd_2026.xlsx"'},
    )


# ==============================================================================
# GÓI 2 — TRỢ LÝ HÀNH CHÍNH CÔNG & PHÁP LÝ ĐỜI SỐNG (CHUẨN HIỆU LỰC 01/07/2025)
# ==============================================================================


class CivicLegalAskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    domain: str | None = Field(default="all")
    as_of_date: str | None = Field(default=None)


class LifeContractAuditRequest(BaseModel):
    contract_type: str = Field(..., pattern="^(thue_nha|lao_dong)$")
    contract_text: str = Field(..., min_length=10, max_length=20000)


class LegalChunkPreviewRequest(BaseModel):
    doc_code: str = Field(..., min_length=2, max_length=80)
    legal_text: str = Field(..., min_length=10, max_length=30000)


class CivicFormGenerateRequest(BaseModel):
    form_type: str = Field(..., min_length=3, max_length=80)
    full_name: str = Field(..., min_length=2, max_length=120)
    cccd: str = Field(default="", max_length=32)
    province_city: str = Field(default="", max_length=100)
    commune_ward: str = Field(default="", max_length=120)
    request_detail: str = Field(default="", max_length=2000)


@router.post("/civic-legal/ask", summary="Ask post-2025-07-01 2-tier administrative procedures & life laws")
def ask_civic_legal(
    payload: CivicLegalAskRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return query_civic_legal_temporal(
        payload.question,
        domain=payload.domain,
        as_of=_parse_as_of(payload.as_of_date),
    )


@router.post("/civic-legal/audit-contract", summary="Audit Rental or Employment contract clauses with statutory citations")
def audit_civic_contract(
    payload: LifeContractAuditRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return audit_life_contract_risks(
        contract_type=payload.contract_type,
        contract_text=payload.contract_text,
    )


@router.post("/civic-legal/chunk-legal", summary="Split statutory legal text strictly by Chương / Điều / Khoản")
def preview_legal_article_chunks(
    payload: LegalChunkPreviewRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    chunks = chunk_vietnamese_legal_text(payload.legal_text, doc_code=payload.doc_code)
    return {
        "doc_code": payload.doc_code,
        "total_chunks": len(chunks),
        "chunks": [
            {
                "chapter": c.chapter,
                "article_no": c.article_no,
                "clause_no": c.clause_no,
                "content": c.content,
            }
            for c in chunks
        ],
    }


@router.get("/civic-legal/forms", summary="List ready-to-print post-2025-07-01 2-tier administrative Word templates")
def list_civic_forms() -> dict[str, object]:
    return {"forms": CIVIC_FORM_TEMPLATES}


@router.post("/civic-legal/forms/generate-docx", summary="Generate ready-to-print 2-tier administrative Word (.docx) form")
def download_civic_form_docx(
    payload: CivicFormGenerateRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> Response:
    try:
        docx_bytes = generate_civic_form_docx(
            form_type=payload.form_type,
            full_name=payload.full_name,
            cccd=payload.cccd,
            province_city=payload.province_city,
            commune_ward=payload.commune_ward,
            request_detail=payload.request_detail,
        )
    except ValueError as exc:
        raise DocumentReadError(str(exc)) from exc

    safe_filename = f"{payload.form_type}.docx"
    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{safe_filename}"'},
    )
