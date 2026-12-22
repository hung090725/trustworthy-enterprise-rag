"""FastAPI routers for Gói 1 (Household Tax 2026) and Gói 2 (Civic Admin & Life Legal 2-Tier Model)."""

from __future__ import annotations

from datetime import datetime, timezone
from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.ai.llm_router import route_llm_4tier
from app.core.exceptions import DocumentReadError
from app.core.feature_flags import feature_flags
from app.core.security import AuthenticatedUser
from app.core.verticals import get_vertical_profile, list_vertical_profiles
from app.rag.service import resolve_request_user
from app.solutions.civic_legal import (
    CIVIC_FORM_TEMPLATES,
    audit_life_contract_risks,
    chunk_vietnamese_legal_text,
    generate_civic_form_docx,
    query_civic_legal_temporal,
)
from app.solutions.enterprise_ops import (
    calculate_three_tier_unit_economics,
    evaluate_agent_action_safety,
    scheduled_jobs_registry,
)
from app.solutions.fpt_suite import (
    ODC_SPACES,
    analyze_spec_change_impact,
    ask_odc_companion,
    export_test_cases_jira_csv,
    export_test_cases_xlsx,
    generate_test_cases_from_spec,
    get_ide_mcp_gateway_config,
    query_internal_ops_standards,
    query_latest_spec_temporal,
)
from app.solutions.household_tax import (
    TAX_CATEGORIES,
    export_household_ledger_xlsx,
    extract_invoice_from_image_bytes,
    household_ledger_store,
    parse_invoice_from_text,
    query_tax_regulations_temporal,
)
from app.solutions.personal_vault import VAULT_CATEGORIES, personal_vault_store
from app.solutions.sme_guard import (
    SME_ROLE_PROFILES,
    ask_sme_guard,
    calculate_sme_saas_roi,
    list_sme_documents_for_role,
)

router = APIRouter(prefix="/api/v1/solutions", tags=["Vietnam Applied AI Suites (Gói 1–4)"])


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


# ==============================================================================
# GÓI 3 — PERSONAL LIFE VAULT (TỦ HỒ SƠ GIA ĐÌNH & HỌC TẬP RIÊNG TƯ)
# ==============================================================================


class VaultAddDocumentRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=200)
    category: str = Field(default="property")
    owner: str = Field(default="Thành viên gia đình", max_length=140)
    content: str = Field(..., min_length=5, max_length=15000)
    clause: str = Field(default="Trang 1 — Nội dung số hóa", max_length=180)
    expiry_date: str | None = Field(default=None)
    reminder_note: str = Field(default="", max_length=300)
    encrypted: bool = Field(default=True)


class VaultAskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    include_encrypted: bool = Field(default=True)
    mask_sensitive: bool = Field(default=True)


@router.get("/vault/documents", summary="List Personal Life Vault documents & upcoming renewal radar")
def list_vault_documents(
    category: str = Query(default="all"),
    mask_sensitive: bool = Query(default=True),
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    out = personal_vault_store.list_documents(
        user.tenant_id,
        category=category,
        mask_sensitive=mask_sensitive,
    )
    out["categories"] = VAULT_CATEGORIES
    return out


@router.post("/vault/documents", summary="Add a family/study record to Personal Life Vault")
def add_vault_document(
    payload: VaultAddDocumentRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    doc = personal_vault_store.add_document(
        tenant_id=user.tenant_id,
        title=payload.title,
        category=payload.category,
        owner=payload.owner,
        content=payload.content,
        clause=payload.clause,
        expiry_date=payload.expiry_date,
        reminder_note=payload.reminder_note,
        encrypted=payload.encrypted,
    )
    return {"status": "saved", "document": doc.to_dict(mask_sensitive=True)}


@router.post("/vault/documents/upload", summary="Snap/upload family document image or PDF for OCR into Vault")
async def upload_vault_document_ocr(
    file: UploadFile = File(...),
    title: str = Form(default=""),
    category: str = Form(default="property"),
    owner: str = Form(default="Thành viên gia đình"),
    expiry_date: str | None = Form(default=None),
    reminder_note: str = Form(default=""),
    encrypted: bool = Form(default=True),
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    raw_bytes = await file.read()
    filename = file.filename or "vault_scan.jpg"
    doc = personal_vault_store.add_document_from_image(
        tenant_id=user.tenant_id,
        raw_bytes=raw_bytes,
        filename=filename,
        title=title or filename,
        category=category,
        owner=owner,
        expiry_date=expiry_date,
        reminder_note=reminder_note,
        encrypted=encrypted,
    )
    return {"status": "ocr_saved", "document": doc.to_dict(mask_sensitive=True)}


@router.post("/vault/ask", summary="Ask Personal Life Vault with page-level citations & medical disclaimer")
def ask_personal_vault(
    payload: VaultAskRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return personal_vault_store.ask(
        tenant_id=user.tenant_id,
        question=payload.question,
        include_encrypted=payload.include_encrypted,
        mask_sensitive=payload.mask_sensitive,
    )


# ==============================================================================
# GÓI 4 — SME KNOWLEDGE & COMPLIANCE AI (10 TÀI LIỆU MẪU + RLS + ZALO CSKH + ROI)
# ==============================================================================


class SmeGuardAskRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1000)
    role_id: str = Field(default="sales")


@router.get("/sme-guard/roles", summary="List SME department RLS role profiles")
def list_sme_guard_roles() -> dict[str, object]:
    return {"roles": list(SME_ROLE_PROFILES.values())}


@router.get("/sme-guard/documents", summary="List the real 10 data/mock_documents/ files with RLS status per role")
def list_sme_guard_documents(
    role_id: str = Query(default="sales"),
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return list_sme_documents_for_role(role_id)


@router.post("/sme-guard/ask", summary="Query SME internal or public_cs documents under strict RLS & Law 91/2025 audit")
def ask_sme_guard_endpoint(
    payload: SmeGuardAskRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return ask_sme_guard(
        tenant_id=user.tenant_id,
        actor_id=user.user_id,
        role_id=payload.role_id,
        question=payload.question,
    )


@router.get("/sme-guard/roi", summary="Calculate 70%-85% direct annual SaaS cost savings for Vietnam SMEs")
def sme_guard_roi_endpoint(
    staff_count: int = Query(default=65, ge=5, le=5000),
    foreign_seat_price_usd: float = Query(default=25.0, ge=5.0, le=200.0),
) -> dict[str, object]:
    return calculate_sme_saas_roi(
        staff_count=staff_count,
        foreign_seat_price_usd=foreign_seat_price_usd,
    )


# ==============================================================================
# OPERATIONS & SUSTAINABILITY (FEATURE FLAGS, 4-TIER ROUTER, AGENT GATE, JOBS, 3-TIER ECON)
# ==============================================================================


class FourTierRouteRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=1500)
    cache_hit: bool = Field(default=False)
    prefer_local: bool = Field(default=False)
    source_doc_count: int = Field(default=1, ge=1, le=20)


class AgentSafetyCheckRequest(BaseModel):
    action_name: str = Field(..., min_length=2, max_length=120)
    target_host: str = Field(default="", max_length=255)


@router.get("/ops/feature-flags", summary="Inspect active production feature flags (immature stubs OFF by default)")
def get_production_feature_flags(_user: AuthenticatedUser = Depends(resolve_request_user)) -> dict[str, object]:
    return {"feature_flags": feature_flags.to_dict()}


@router.post("/ops/route-preview", summary="Simulate 4-Tier Intelligent LLM Router (Dec 2026 pricing, Gemini 2.5 retired)")
def preview_four_tier_router(
    payload: FourTierRouteRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    decision = route_llm_4tier(
        payload.question,
        cache_hit=payload.cache_hit,
        prefer_local=payload.prefer_local,
        source_doc_count=payload.source_doc_count,
    )
    return decision.to_dict()


@router.post("/ops/agent-policy", summary="Evaluate Agent Allow / Ask (HITL) / Deny + SSRF egress guard")
def check_agent_safety_policy(
    payload: AgentSafetyCheckRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return evaluate_agent_action_safety(payload.action_name, target_host=payload.target_host)


@router.get("/ops/scheduled-jobs", summary="List proactive scheduled automation jobs (Tax, Vault, Legal, Debt)")
def list_scheduled_jobs(_user: AuthenticatedUser = Depends(resolve_request_user)) -> dict[str, object]:
    return {"jobs": scheduled_jobs_registry.list_jobs()}


@router.post("/ops/scheduled-jobs/{job_id}/toggle", summary="Toggle active/paused state of a scheduled automation job")
def toggle_scheduled_job(
    job_id: str,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    try:
        job = scheduled_jobs_registry.toggle_job(job_id)
    except KeyError as exc:
        raise DocumentReadError(str(exc)) from exc
    return {"status": "updated", "job": job}


@router.get("/ops/unit-economics", summary="Calculate sustainable 3-tier business unit economics (Dec 2026 API pricing)")
def get_three_tier_unit_economics(
    free_users: int = Query(default=12000, ge=0, le=500000),
    pro_users: int = Query(default=650, ge=0, le=100000),
    sme_clients: int = Query(default=35, ge=0, le=10000),
) -> dict[str, object]:
    return calculate_three_tier_unit_economics(
        free_users=free_users,
        pro_users=pro_users,
        sme_clients=sme_clients,
    )


# ==============================================================================
# TRỤC A — FPT SOFTWARE ENTERPRISE SUITE (A1 SPEC/QA, A2 LEGACY ODC, A3 IDE MCP, A4 iKHIẾN OPS)
# ==============================================================================


class SpecTestCaseRequest(BaseModel):
    spec_name: str = Field(default="画面仕様書_Login_v2.0.xlsx", max_length=200)
    screen_or_module: str = Field(default="SCR-001_Login", max_length=120)
    spec_text: str = Field(..., min_length=10, max_length=20000)
    project_key: str = Field(default="FPT", min_length=2, max_length=20)


class SpecImpactRequest(BaseModel):
    old_label: str = Field(default="Spec v1.0", max_length=80)
    new_label: str = Field(default="Spec v2.0", max_length=80)
    old_spec_text: str = Field(..., min_length=5, max_length=20000)
    new_spec_text: str = Field(..., min_length=5, max_length=20000)


class OdcAskRequest(BaseModel):
    assigned_odc_id: str = Field(default="ODC-JP-BANK-01")
    requested_odc_id: str | None = Field(default=None)
    question: str = Field(..., min_length=2, max_length=1000)


@router.post("/fpt/spec/ask", summary="A1: Query multi-version JA/EN/VI Specs strictly returning the latest active version")
def fpt_ask_latest_spec(
    payload: TemporalQuestionRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return query_latest_spec_temporal(payload.question, as_of=_parse_as_of(payload.as_of_date))


@router.post("/fpt/spec/test-cases", summary="A1: Generate structured QA Test Cases from JA/EN/VI Spec")
def fpt_generate_test_cases(
    payload: SpecTestCaseRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    cases = generate_test_cases_from_spec(
        spec_name=payload.spec_name,
        screen_or_module=payload.screen_or_module,
        spec_text=payload.spec_text,
    )
    return {"spec_name": payload.spec_name, "total_test_cases": len(cases), "test_cases": cases}


@router.post("/fpt/spec/test-cases/export-xlsx", summary="A1: Export generated QA Test Cases to formatted Excel (.xlsx)")
def fpt_export_test_cases_xlsx(
    payload: SpecTestCaseRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> Response:
    data = export_test_cases_xlsx(
        spec_name=payload.spec_name,
        screen_or_module=payload.screen_or_module,
        spec_text=payload.spec_text,
    )
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="spec_test_cases.xlsx"'},
    )


@router.post("/fpt/spec/test-cases/export-jira-csv", summary="A1: Export generated QA Test Cases to Jira/Xray CSV")
def fpt_export_test_cases_jira_csv(
    payload: SpecTestCaseRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> Response:
    data = export_test_cases_jira_csv(
        project_key=payload.project_key,
        spec_name=payload.spec_name,
        screen_or_module=payload.screen_or_module,
        spec_text=payload.spec_text,
    )
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="spec_jira_test_cases.csv"'},
    )


@router.post("/fpt/spec/impact-analysis", summary="A1: Analyze Spec version change impact on screens, APIs & QA")
def fpt_spec_impact_analysis(
    payload: SpecImpactRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return analyze_spec_change_impact(
        old_label=payload.old_label,
        new_label=payload.new_label,
        old_spec_text=payload.old_spec_text,
        new_spec_text=payload.new_spec_text,
    )


@router.get("/fpt/odc/spaces", summary="A2: List isolated Legacy Modernization ODC workspaces")
def fpt_list_odc_spaces(_user: AuthenticatedUser = Depends(resolve_request_user)) -> dict[str, object]:
    return {"spaces": list(ODC_SPACES.values())}


@router.post("/fpt/odc/ask", summary="A2: Ask Legacy Modernization ODC Companion under strict project isolation")
def fpt_ask_odc(
    payload: OdcAskRequest,
    user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return ask_odc_companion(
        tenant_id=user.tenant_id,
        actor_id=user.user_id,
        assigned_odc_id=payload.assigned_odc_id,
        requested_odc_id=payload.requested_odc_id,
        question=payload.question,
    )


@router.get("/fpt/mcp/ide-config", summary="A3: Get hardened MCP Gateway JSON config for CodeVista/VS Code/Cursor/Claude Code")
def fpt_ide_mcp_config(
    base_url: str = Query(default="http://127.0.0.1:8000"),
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return get_ide_mcp_gateway_config(base_url=base_url)


@router.post("/fpt/ops/ask", summary="A4: Query ISO 27001 / ISO 42001 / CMMI L5 & internal operations knowledge (iKhiến)")
def fpt_internal_ops_ask(
    payload: TemporalQuestionRequest,
    _user: AuthenticatedUser = Depends(resolve_request_user),
) -> dict[str, object]:
    return query_internal_ops_standards(payload.question)


@router.get("/verticals", summary="Trục B: List all configured Enterprise (5 FPT sectors) & Vietnam Community Vertical Profiles")
def list_axis_b_verticals(
    axis: str | None = Query(default=None, description="Filter by 'axis_b_enterprise', 'axis_b_community', or 'core'"),
) -> dict[str, object]:
    profiles = list_vertical_profiles(axis=axis)
    return {
        "total": len(profiles),
        "axis_filter": axis or "all",
        "verticals": profiles,
    }


@router.get("/verticals/{vertical_id}", summary="Trục B: Get single Industry or Community Vertical Profile configuration")
def get_axis_b_vertical(vertical_id: str) -> dict[str, object]:
    return get_vertical_profile(vertical_id).to_dict()
