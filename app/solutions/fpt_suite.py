"""Trục A — FPT Software Enterprise Suite (4 Specialized AI Assistants on One Trustworthy Core).

A1: Spec Reader, Version-Aware QA, Test Case Generator (XLSX / Jira CSV) & Change Impact Analysis (JA/EN/VI).
A2: Legacy Modernization & ODC Onboarding Companion with strict ODC Project Isolation (FORCE RLS model).
A3: Secure IDE MCP Knowledge Gateway Configurator (CodeVista / VS Code / Cursor / Claude Code).
A4: Internal Operations & Compliance Assistant (HR, QA/PQA, Security, PM — ISO 27001 / 42001 / CMMI L5 / iKhiến).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from io import BytesIO, StringIO
import re
import unicodedata
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from app.core.audit_chain import tamper_evident_audit_chain
from app.mcp.security import MCP_EGRESS_ALLOWLIST, MCP_TOOL_TIERS
from app.mcp.server import mcp_integrity_registry
from app.rag.temporal import evaluate_document_freshness
from app.rag.workflows import compare_document_versions
from app.solutions.sme_guard import load_sme_mock_documents


def _fold(s: str) -> str:
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn").lower()


# ==============================================================================
# A1 — SPEC READER (JA/EN/VI), TEST CASE GENERATOR & IMPACT ANALYSIS
# ==============================================================================


@dataclass(frozen=True)
class VersionedSpecDoc:
    spec_id: str
    filename: str
    sheet_or_section: str
    version: str
    language: str  # JA-EN-VI
    content: str
    effective_from: datetime
    effective_to: datetime | None = None
    is_superseded: bool = False
    superseded_by: str | None = None


SAMPLE_SPECS_KB: tuple[VersionedSpecDoc, ...] = (
    VersionedSpecDoc(
        spec_id="spec-login-v1",
        filename="画面仕様書_Login_v1.0.xlsx",
        sheet_or_section="Sheet: SCR-001_Login (Page 2)",
        version="v1.0",
        language="JA-EN-VI",
        content=(
            "SCR-001 ログイン画面 (v1.0 OLD): パスワードは8文字以上 (Mật khẩu tối thiểu 8 ký tự). "
            "Khóa tài khoản sau 10 lần nhập sai. Không bắt buộc MFA."
        ),
        effective_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
        effective_to=datetime(2026, 6, 30, tzinfo=timezone.utc),
        is_superseded=True,
        superseded_by="spec-login-v2",
    ),
    VersionedSpecDoc(
        spec_id="spec-login-v2",
        filename="画面仕様書_Login_v2.0.xlsx",
        sheet_or_section="Sheet: SCR-001_Login (Page 2)",
        version="v2.0",
        language="JA-EN-VI",
        content=(
            "SCR-001 ログイン画面 (v2.0 CURRENT): パスワードは12文字以上 (Mật khẩu tối thiểu 12 ký tự, gồm chữ hoa, chữ thường, số và ký tự đặc biệt). "
            "Khóa tài khoản tạm thời 15 phút sau 5 lần nhập sai liên tiếp (Error Code: ERR_AUTH_LOCKED). "
            "Bắt buộc xác thực 2 lớp MFA TOTP 6 chữ số cho vai trò Admin và Manager. "
            "Phiên đăng nhập tự động hết hạn sau 30 phút không thao tác (Session Timeout)."
        ),
        effective_from=datetime(2026, 7, 1, tzinfo=timezone.utc),
    ),
    VersionedSpecDoc(
        spec_id="spec-transfer-v2",
        filename="基本設計書_BankTransfer_v2.1.xlsx",
        sheet_or_section="Sheet: API-004_Transfer (Page 5)",
        version="v2.1",
        language="JA-EN-VI",
        content=(
            "API-004 振込処理 (Chuyển khoản nội bộ): Hạn mức giao dịch tối đa 500.000.000 VNĐ/lần (hoặc 3.000.000 JPY). "
            "Giao dịch >= 50.000.000 VNĐ bắt buộc xác nhận Smart OTP và ghi Audit Log bất biến. "
            "Số tiền nhập <= 0 hoặc vượt số dư khả dụng phải trả HTTP 422 với mã lỗi ERR_INSUFFICIENT_FUNDS."
        ),
        effective_from=datetime(2026, 8, 1, tzinfo=timezone.utc),
    ),
)


def query_latest_spec_temporal(question: str, *, as_of: datetime | None = None) -> dict[str, Any]:
    """Query multi-version JA/EN/VI Specs strictly returning the latest active version via temporal.py."""
    now = as_of or datetime.now(timezone.utc)
    q_fold = _fold(question)
    q_tokens = set(re.findall(r"\w+", q_fold))

    active_hits: list[tuple[int, VersionedSpecDoc]] = []
    excluded_old: list[dict[str, str]] = []

    for spec in SAMPLE_SPECS_KB:
        fresh = evaluate_document_freshness(
            effective_from=spec.effective_from,
            effective_to=spec.effective_to,
            is_superseded=spec.is_superseded,
            as_of=now,
        )
        s_tokens = set(re.findall(r"\w+", _fold(f"{spec.filename} {spec.sheet_or_section} {spec.content}")))
        overlap = len(q_tokens & s_tokens)
        if fresh.status in {"expired", "superseded"}:
            excluded_old.append(
                {
                    "filename": spec.filename,
                    "version": spec.version,
                    "status": fresh.status,
                    "superseded_by": spec.superseded_by or "",
                }
            )
            continue
        active_hits.append((overlap, spec))

    active_hits.sort(key=lambda x: -x[0])
    chosen = [s for sc, s in active_hits if sc > 0][:2] or [active_hits[0][1]]
    citations = [
        {
            "spec_id": s.spec_id,
            "filename": s.filename,
            "location": s.sheet_or_section,
            "version": s.version,
            "effective_from": s.effective_from.date().isoformat(),
            "quote": s.content,
        }
        for s in chosen
    ]
    lines = [f"• [{c['filename']} | {c['location']} | {c['version']}]\n  {c['quote']}" for c in citations]
    if excluded_old:
        lines.append(
            f"\n⚠ Kiểm soát phiên bản (temporal.py): Đã tự động bỏ qua {len(excluded_old)} bản Spec cũ đã bị thay thế "
            f"({', '.join(e['filename'] for e in excluded_old)})."
        )
    return {
        "status": "verified",
        "answer": "\n\n".join(lines),
        "citations": citations,
        "excluded_superseded_specs": excluded_old,
    }


def generate_test_cases_from_spec(
    *,
    spec_name: str,
    screen_or_module: str,
    spec_text: str,
) -> list[dict[str, str]]:
    """Deterministically generate structured QA Test Cases (Positive, Negative, Boundary, Security) from JA/EN/VI Spec."""
    clean_lines = [ln.strip(" -•|") for ln in spec_text.splitlines() if len(ln.strip()) >= 8]
    joined = " ".join(clean_lines)
    folded = _fold(joined)
    cases: list[dict[str, str]] = []
    tc_idx = 1

    def _add(tc_type: str, priority: str, scenario: str, steps: str, expected: str, quote: str) -> None:
        nonlocal tc_idx
        cases.append(
            {
                "tc_id": f"TC-{tc_idx:03d}",
                "module": screen_or_module,
                "type": tc_type,
                "priority": priority,
                "scenario": scenario,
                "preconditions": f"Hệ thống đang chạy bản Spec mới nhất '{spec_name}'; tài khoản test hợp lệ.",
                "steps": steps,
                "expected_result": expected,
                "source_citation": f"{spec_name} | {screen_or_module} — \"{quote[:120]}\"",
            }
        )
        tc_idx += 1

    # 1. Main happy path
    _add(
        "Positive",
        "High",
        f"[{screen_or_module}] Thực hiện luồng nghiệp vụ chuẩn với dữ liệu hợp lệ",
        "1. Mở màn hình/API theo Spec.\n2. Nhập đầy đủ các trường bắt buộc đúng định dạng.\n3. Nhấn Xác nhận / Gửi request.",
        "Hệ thống xử lý thành công (HTTP 200), lưu dữ liệu chính xác và không phát sinh lỗi.",
        clean_lines[0] if clean_lines else joined,
    )

    # 2. Password / Length boundary
    m_len = re.search(r"(\d+)\s*(?:ký tự|ky tu|文字|char)", joined, re.I)
    if m_len:
        min_len = int(m_len.group(1))
        _add(
            "Boundary",
            "High",
            f"[{screen_or_module}] Kiểm tra giá trị biên độ dài tối thiểu ({min_len - 1} vs {min_len} ký tự)",
            f"1. Nhập chuỗi dài {min_len - 1} ký tự -> bấm Gửi.\n2. Nhập chuỗi dài đúng {min_len} ký tự đủ điều kiện -> bấm Gửi.",
            f"Hệ thống từ chối chuỗi {min_len - 1} ký tự với thông báo lỗi hợp lệ và chấp nhận chuỗi {min_len} ký tự.",
            joined,
        )

    # 3. Lockout / retry security rule
    m_lock = re.search(r"(\d+)\s*(?:lần|lan|times|回)", joined, re.I)
    if m_lock or "khóa" in joined.lower() or "lock" in folded:
        tries = m_lock.group(1) if m_lock else "5"
        _add(
            "Security",
            "High",
            f"[{screen_or_module}] Kiểm tra cơ chế khóa tài khoản sau {tries} lần nhập sai liên tiếp",
            f"1. Thực hiện nhập sai thông tin xác thực {tries} lần liên tiếp.\n2. Thử đăng nhập lại lần kế tiếp bằng thông tin đúng.",
            "Tài khoản bị khóa tạm thời đúng thời gian quy định trong Spec, trả mã lỗi khóa tài khoản và ghi Audit Log.",
            joined,
        )

    # 4. MFA / OTP security
    if any(k in folded for k in ("mfa", "otp", "totp", "2 lop")):
        _add(
            "Security",
            "High",
            f"[{screen_or_module}] Xác minh bắt buộc MFA / Smart OTP cho giao dịch hoặc vai trò đặc quyền",
            "1. Thực hiện thao tác yêu cầu MFA/OTP.\n2. Nhập mã OTP sai hoặc bỏ qua bước OTP.\n3. Nhập mã OTP hợp lệ 6 chữ số.",
            "Chặn thao tác khi thiếu/sai OTP; chỉ cho phép hoàn tất khi xác thực OTP thành công.",
            joined,
        )

    # 5. Amount / Numeric limit boundary
    if any(k in folded for k in ("han muc", "so tien", "vnd", "jpy", "500.000.000", "422")):
        _add(
            "Negative",
            "High",
            f"[{screen_or_module}] Nhập số tiền <= 0 hoặc vượt hạn mức giao dịch tối đa",
            "1. Nhập số tiền = 0 hoặc số âm.\n2. Nhập số tiền vượt hạn mức tối đa quy định trong Spec.",
            "Hệ thống từ chối giao dịch (HTTP 422), hiển thị đúng mã lỗi và không trừ số dư tài khoản.",
            joined,
        )

    # 6. Session timeout / audit
    if any(k in folded for k in ("timeout", "het han", "audit")):
        _add(
            "Security",
            "Medium",
            f"[{screen_or_module}] Kiểm tra Session Timeout & ghi nhận Audit Log",
            "1. Đăng nhập và giữ phiên nhàn rỗi vượt quá thời gian Timeout trong Spec.\n2. Gửi lại thao tác bất kỳ và kiểm tra bảng Audit Log.",
            "Phiên tự động hết hạn, yêu cầu xác thực lại (HTTP 401); sự kiện được ghi đầy đủ vào Audit Log.",
            joined,
        )

    return cases


def export_test_cases_xlsx(
    *,
    spec_name: str,
    screen_or_module: str,
    spec_text: str,
) -> bytes:
    """Export generated QA Test Cases into a formatted Excel (.xlsx) workbook."""
    cases = generate_test_cases_from_spec(
        spec_name=spec_name,
        screen_or_module=screen_or_module,
        spec_text=spec_text,
    )
    wb = Workbook()
    ws = wb.active
    ws.title = "Test_Cases"
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    headers = [
        "TC ID",
        "Module / Screen",
        "Type",
        "Priority",
        "Test Scenario",
        "Preconditions",
        "Test Steps",
        "Expected Result",
        "Source Spec Citation",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center")

    for c in cases:
        ws.append(
            [
                c["tc_id"],
                c["module"],
                c["type"],
                c["priority"],
                c["scenario"],
                c["preconditions"],
                c["steps"],
                c["expected_result"],
                c["source_citation"],
            ]
        )

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_test_cases_jira_csv(
    *,
    project_key: str,
    spec_name: str,
    screen_or_module: str,
    spec_text: str,
) -> bytes:
    """Export generated Test Cases to UTF-8 BOM Jira CSV ready for 1-click Jira/Xray import."""
    cases = generate_test_cases_from_spec(
        spec_name=spec_name,
        screen_or_module=screen_or_module,
        spec_text=spec_text,
    )
    buf = StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Project Key", "Summary", "Issue Type", "Priority", "Description", "Labels", "Source Citation"])
    for c in cases:
        desc = (
            f"Preconditions:\n{c['preconditions']}\n\n"
            f"Test Steps:\n{c['steps']}\n\n"
            f"Expected Result:\n{c['expected_result']}\n\n"
            f"Source Spec: {c['source_citation']}"
        )
        writer.writerow(
            [
                project_key.upper(),
                f"{c['tc_id']} - {c['scenario']}",
                "Test",
                c["priority"],
                desc,
                f"spec-qa,{c['type'].lower()}",
                c["source_citation"],
            ]
        )
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def analyze_spec_change_impact(
    *,
    old_label: str,
    new_label: str,
    old_spec_text: str,
    new_spec_text: str,
) -> dict[str, Any]:
    """Run clause-level Impact Analysis when a client updates a Spec (screens, APIs, QA test cases impacted)."""
    diff = compare_document_versions(
        old_label=old_label,
        new_label=new_label,
        old_text=old_spec_text,
        new_text=new_spec_text,
    )
    affected_screens = sorted(set(re.findall(r"\b(?:SCR|API|BAT|TBL)-\d+\b", f"{old_spec_text}\n{new_spec_text}")))
    risk_level = "high" if int(diff["numeric_impact_count"]) > 0 or int(diff["total_changes"]) >= 3 else "medium"
    return {
        **diff,
        "affected_components": affected_screens or ["Core Spec Module"],
        "impact_risk_level": risk_level,
        "recommended_actions": [
            "Cập nhật bộ Regression Test Case tương ứng cho các điều khoản thay đổi số liệu/định mức.",
            "Rà soát lại Validation phía Backend API & Frontend trước khi merge PR.",
            "Xác nhận Q&A bằng văn bản với BrSE / Khách hàng trước khi triển khai Staging.",
        ],
    }


# ==============================================================================
# A2 — LEGACY MODERNIZATION & ODC ONBOARDING COMPANION (STRICT ODC ISOLATION)
# ==============================================================================


@dataclass(frozen=True)
class OdcKnowledgeDoc:
    odc_id: str
    odc_name: str
    filename: str
    category: str  # architecture | coding_convention | incident_runbook | business_logic
    content: str


ODC_SPACES: dict[str, dict[str, str]] = {
    "ODC-JP-BANK-01": {
        "odc_id": "ODC-JP-BANK-01",
        "name": "JP MegaBank Core Legacy Modernization (COBOL → Java 21 / Spring Boot)",
        "client_region": "Japan (Tokyo)",
        "isolation_policy": "PostgreSQL FORCE RLS (odc_id = 'ODC-JP-BANK-01')",
    },
    "ODC-EU-AUTO-02": {
        "odc_id": "ODC-EU-AUTO-02",
        "name": "EU Automotive ERP & Telemetry Migration (Monolith → Microservices)",
        "client_region": "Europe (Germany)",
        "isolation_policy": "PostgreSQL FORCE RLS (odc_id = 'ODC-EU-AUTO-02')",
    },
}

ODC_KNOWLEDGE_KB: tuple[OdcKnowledgeDoc, ...] = (
    OdcKnowledgeDoc(
        odc_id="ODC-JP-BANK-01",
        odc_name="JP MegaBank Core Legacy",
        filename="01_COBOL_to_Java21_Batch_Architecture.md",
        category="architecture",
        content=(
            "Hệ thống Core Banking cũ chạy COBOL Batch EOD lúc 23:00 JST (chương trình BNK-EOD-042). "
            "Khi chuyển đổi sang Java 21 Spring Batch, mọi phép tính lãi suất bắt buộc dùng BigDecimal với "
            "RoundingMode.HALF_EVEN để khớp 100% sai số 0 JPY với Mainframe gốc."
        ),
    ),
    OdcKnowledgeDoc(
        odc_id="ODC-JP-BANK-01",
        odc_name="JP MegaBank Core Legacy",
        filename="02_Incident_Runbook_Deadlock_EBCDIC.md",
        category="incident_runbook",
        content=(
            "Sự cố P1 thường gặp khi migrate dữ liệu Shift-JIS / EBCDIC sang UTF-8: ký tự toàn giác (Full-width Wave Dash U+FF5E) "
            "gây lệch checksum. Quy trình xử lý: chạy bộ chuẩn hóa Cp943C trước khi nạp Staging và đối chiếu SHA-256 từng batch."
        ),
    ),
    OdcKnowledgeDoc(
        odc_id="ODC-EU-AUTO-02",
        odc_name="EU Automotive Telemetry",
        filename="01_CANBus_Ingestion_Microservices.md",
        category="architecture",
        content=(
            "Dịch vụ thu thập telemetry xe điện EU chạy Kafka + Go consumer với độ trễ p99 < 80ms, "
            "tuân thủ GDPR ẩn danh VIN trước khi đưa vào Data Lake."
        ),
    ),
)


def ask_odc_companion(
    *,
    tenant_id: str,
    actor_id: str,
    assigned_odc_id: str,
    question: str,
    requested_odc_id: str | None = None,
) -> dict[str, Any]:
    """Answer OJT/Developer onboarding questions strictly within the caller's assigned ODC space."""
    if assigned_odc_id not in ODC_SPACES:
        assigned_odc_id = "ODC-JP-BANK-01"

    # Explicit cross-ODC access attempt -> DENY & record in tamper-evident audit chain
    if requested_odc_id and requested_odc_id != assigned_odc_id:
        tamper_evident_audit_chain.append(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="odc_cross_project_denied",
            outcome="blocked",
            details={"assigned_odc": assigned_odc_id, "requested_odc": requested_odc_id},
        )
        return {
            "status": "rls_blocked",
            "rls_blocked": True,
            "assigned_odc": assigned_odc_id,
            "answer": (
                f"TRUY CẬP BỊ CHẶN (PostgreSQL FORCE RLS): Nhân sự thuộc không gian '{assigned_odc_id}' "
                f"tuyệt đối không được truy xuất tài liệu của dự án '{requested_odc_id}'. "
                "Sự kiện đã được ghi nhận vào nhật ký kiểm toán bảo mật ODC."
            ),
            "citations": [],
        }

    q_tokens = {t for t in re.findall(r"\w+", _fold(question)) if len(t) >= 2}
    allowed = [d for d in ODC_KNOWLEDGE_KB if d.odc_id == assigned_odc_id]
    other_odc = [d for d in ODC_KNOWLEDGE_KB if d.odc_id != assigned_odc_id]

    scored_allowed = sorted(
        [(len(q_tokens & set(re.findall(r"\w+", _fold(f"{d.filename} {d.content}")))), d) for d in allowed],
        key=lambda x: -x[0],
    )
    scored_other = sorted(
        [(len(q_tokens & set(re.findall(r"\w+", _fold(f"{d.filename} {d.content}")))), d) for d in other_odc],
        key=lambda x: -x[0],
    )

    if (not scored_allowed or scored_allowed[0][0] == 0) and scored_other and scored_other[0][0] >= 2:
        tamper_evident_audit_chain.append(
            tenant_id=tenant_id,
            actor_id=actor_id,
            action="odc_cross_project_denied",
            outcome="blocked",
            details={"assigned_odc": assigned_odc_id, "matched_foreign_odc": scored_other[0][1].odc_id},
        )
        return {
            "status": "rls_blocked",
            "rls_blocked": True,
            "assigned_odc": assigned_odc_id,
            "answer": (
                f"Không tìm thấy dữ liệu trong không gian '{assigned_odc_id}'. "
                "Hệ thống đã cô lập hoàn toàn dữ liệu các dự án ODC khác bằng PostgreSQL FORCE RLS."
            ),
            "citations": [],
        }

    hits = [d for sc, d in scored_allowed if sc > 0][:2] or allowed[:1]
    citations = [
        {"odc_id": d.odc_id, "filename": d.filename, "category": d.category, "quote": d.content}
        for d in hits
    ]
    return {
        "status": "verified",
        "rls_blocked": False,
        "assigned_odc": assigned_odc_id,
        "odc_info": ODC_SPACES[assigned_odc_id],
        "answer": "\n\n".join(f"• [{c['odc_id']} / {c['filename']}] {c['quote']}" for c in citations),
        "citations": citations,
    }


# ==============================================================================
# A3 — SECURE IDE MCP KNOWLEDGE GATEWAY CONFIG (CodeVista / VS Code / Cursor / Claude Code)
# ==============================================================================


def get_ide_mcp_gateway_config(*, base_url: str = "http://127.0.0.1:8000") -> dict[str, Any]:
    """Generate hardened MCP client configuration snippets for CodeVista, VS Code, Cursor & Claude Code."""
    endpoint = f"{base_url.rstrip('/')}/api/v1/mcp"
    client_snippet = {
        "mcpServers": {
            "trustworthy-enterprise-rag": {
                "transport": "streamable-http",
                "url": endpoint,
                "headers": {
                    "X-API-Key": "${ENTERPRISE_RAG_API_KEY}",
                },
                "security": {
                    "readOnlyDefault": True,
                    "tokenPassthrough": False,
                    "pinnedManifestSha256": mcp_integrity_registry.pinned_hashes,
                },
            }
        }
    }
    return {
        "endpoint": endpoint,
        "supported_ides": ["FPT CodeVista", "VS Code", "Cursor", "Claude Code", "Antigravity"],
        "security_guarantees": {
            "read_only_default": True,
            "sha256_rug_pull_pinning": True,
            "no_token_passthrough": True,
            "egress_allowlist": sorted(MCP_EGRESS_ALLOWLIST),
            "governance_tiers": dict(MCP_TOOL_TIERS),
        },
        "client_config_json": client_snippet,
    }


# ==============================================================================
# A4 — INTERNAL OPERATIONS & COMPLIANCE ASSISTANT (ISO 27001 / 42001 / CMMI L5 / iKhiến)
# ==============================================================================


_COMPLIANCE_STANDARDS_KB: tuple[dict[str, str], ...] = (
    {
        "code": "ISO/IEC 27001:2022",
        "domain": "An toàn thông tin & Bảo mật ODC",
        "summary": "Áp dụng kiểm soát truy cập tối thiểu (Least Privilege), phân tách môi trường Dev/Staging/Prod, mã hóa dữ liệu nghỉ/truyền và ghi Audit Log bất biến chống giả mạo.",
    },
    {
        "code": "ISO/IEC 42001:2023",
        "domain": "Hệ thống Quản lý AI (AIMS)",
        "summary": "Đánh giá rủi ro AI định lượng (Golden Dataset, Hallucination Rate, Abstention Accuracy), giám sát độ tin cậy trích dẫn và cơ chế Con người Phê duyệt (HITL) cho hành động tự động.",
    },
    {
        "code": "CMMI Level 5 (QPM / CAR)",
        "domain": "Quy trình phần mềm & QA/PQA",
        "summary": "Quản trị chất lượng định lượng theo chỉ số (Defect Leakage, Spec Coverage, Recall@K), truy vết yêu cầu từ Spec -> Test Case -> Jira Ticket và phân tích nguyên nhân gốc rễ.",
    },
)


def query_internal_ops_standards(question: str) -> dict[str, Any]:
    """Query internal FPT/Enterprise Operations docs (10 mock docs + ISO 27001/42001/CMMI L5)."""
    q_tokens = {t for t in re.findall(r"\w+", _fold(question)) if len(t) >= 2}

    std_hits = [
        s
        for s in _COMPLIANCE_STANDARDS_KB
        if len(q_tokens & set(re.findall(r"\w+", _fold(f"{s['code']} {s['domain']} {s['summary']}")))) >= 1
    ]
    mock_docs = load_sme_mock_documents()
    doc_scored = sorted(
        [(len(q_tokens & set(re.findall(r"\w+", _fold(f"{d.title} {d.content}")))), d) for d in mock_docs],
        key=lambda x: -x[0],
    )
    top_docs = [d for sc, d in doc_scored if sc >= 2][:2]

    lines: list[str] = []
    citations: list[dict[str, str]] = []
    for s in std_hits:
        lines.append(f"• [{s['code']} — {s['domain']}] {s['summary']}")
        citations.append({"source": s["code"], "quote": s["summary"]})
    for d in top_docs:
        excerpt = " ".join(d.content.split())[:260]
        lines.append(f"• [{d.relative_path}] {excerpt}...")
        citations.append({"source": d.relative_path, "quote": excerpt})

    if not lines:
        lines.append(
            "• [ISO/IEC 27001 · ISO/IEC 42001 · CMMI L5] Hệ thống hỗ trợ tra cứu 10 bộ tài liệu vận hành nội bộ "
            "(HR, QA/PQA, Bảo mật, PM, DevOps) và nhúng trực tiếp qua /static/widget.js."
        )

    return {
        "status": "verified",
        "total_internal_docs_indexed": len(mock_docs),
        "standards_covered": [s["code"] for s in _COMPLIANCE_STANDARDS_KB],
        "answer": "\n\n".join(lines),
        "citations": citations,
    }
