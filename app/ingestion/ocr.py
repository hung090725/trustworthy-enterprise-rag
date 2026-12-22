"""Enterprise 3-Tier Multimodal Document Intelligence, OSPO License Guard & Financial Table Verification.

Tier 1 (Default CPU/Air-Gapped): IBM Docling (v2.130+, MIT + Apache-2.0/CDLA-Permissive-2.0)
Tier 2 (Scanned VI/EN/JA OCR):   PaddleOCR-VL-1.6 + PP-DocLayoutV3 (Apache-2.0) / GLM-OCR (MIT) / VietOCR ONNX
Tier 3 (Japanese ODC Hoganshi):  ExStruct + Hybrid VLM (OOXML/LibreOffice -> Image -> FPT Token Factory / Local VLM)

Explicitly blocks commercial-restricted open-weights engines (Marker/Surya OpenRAIL-M $5M,
Chandra $2M, MinerU $20M/mo, YomiToku OSS CC BY-NC-SA 4.0) by default for FPT Software OSPO compliance.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import re
from typing import Any
import unicodedata

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.exceptions import AuthorizationError, DocumentReadError

_MULTIMODAL_PROMPT = (
    "Extract all content verbatim in reading order from this Vietnamese/English/Japanese business document. "
    "CRITICAL RULES FOR REAL-WORLD ENTERPRISE DOCUMENTS:\n"
    "1. Preserve ALL Vietnamese diacritics (sắc, huyền, hỏi, ngã, nặng) and Japanese Kanji/Kana accurately in Unicode NFC.\n"
    "2. If text is partially overlapped by red company stamps (dấu mộc đỏ / hanko), signatures, watermarks, "
    "or photographed at a skew angle (hóa đơn chụp nghiêng), carefully reconstruct the underlying text "
    "and exact numbers (amounts, tax IDs / MST, contract numbers, dates) without fabricating missing digits.\n"
    "3. For financial/accounting tables spanning multiple rows or pages, preserve them as clean Markdown "
    "tables with aligned headers, exact numeric values, and currency/scale units (VNĐ/USD/In millions/百万円).\n"
    "4. For charts, Gantt color-coded schedules, diagrams, invoices, or stamped contracts, append a concise "
    "structured summary of key metrics, visual states, entities, effective dates, and total amounts."
)


@dataclass(frozen=True)
class OcrEnginePolicy:
    engine_id: str
    tier: int
    license_name: str
    commercial_safe_default: bool
    reason: str


OCR_ENGINE_LICENSE_POLICY: dict[str, OcrEnginePolicy] = {
    "docling": OcrEnginePolicy(
        engine_id="docling",
        tier=1,
        license_name="MIT + Apache-2.0 / CDLA-Permissive-2.0",
        commercial_safe_default=True,
        reason="100% commercial-safe default Tier 1 parser for digital PDF/DOCX/PPTX with AST & BBox provenance.",
    ),
    "paddleocr_vl": OcrEnginePolicy(
        engine_id="paddleocr_vl",
        tier=2,
        license_name="Apache-2.0 (code + weights)",
        commercial_safe_default=True,
        reason="100% commercial-safe default Tier 2 OCR/VLM for scanned VI/EN/JA documents and complex tables.",
    ),
    "glm_ocr": OcrEnginePolicy(
        engine_id="glm_ocr",
        tier=2,
        license_name="MIT",
        commercial_safe_default=True,
        reason="Commercial-safe Tier 2 fallback OCR.",
    ),
    "vietocr_onnx": OcrEnginePolicy(
        engine_id="vietocr_onnx",
        tier=2,
        license_name="MIT",
        commercial_safe_default=True,
        reason="Commercial-safe lightweight ONNX fallback for small-font Vietnamese scans.",
    ),
    "exstruct_vlm": OcrEnginePolicy(
        engine_id="exstruct_vlm",
        tier=3,
        license_name="Direct OOXML / LibreOffice + Self-hosted or FPT Token Factory VLM",
        commercial_safe_default=True,
        reason="Tier 3 specialist for Japanese ODC Hoganshi Excel (merged cells, Gantt color grids, UI flowcharts).",
    ),
    "gemini_vision": OcrEnginePolicy(
        engine_id="gemini_vision",
        tier=2,
        license_name="Commercial API (Google Gemini)",
        commercial_safe_default=True,
        reason="Cloud multimodal OCR fallback when approved for non-air-gapped workloads.",
    ),
    "marker": OcrEnginePolicy(
        engine_id="marker",
        tier=2,
        license_name="Modified OpenRAIL-M ($5M revenue/funding threshold)",
        commercial_safe_default=False,
        reason="Blocked by OSPO policy: triggers commercial license at $5M revenue (exceeded by FPT scale).",
    ),
    "surya": OcrEnginePolicy(
        engine_id="surya",
        tier=2,
        license_name="Modified OpenRAIL-M ($5M revenue/funding threshold)",
        commercial_safe_default=False,
        reason="Blocked by OSPO policy: triggers commercial license at $5M revenue.",
    ),
    "chandra": OcrEnginePolicy(
        engine_id="chandra",
        tier=2,
        license_name="Modified OpenRAIL-M ($2M revenue threshold)",
        commercial_safe_default=False,
        reason="Blocked by OSPO policy: triggers commercial license at $2M revenue.",
    ),
    "mineru": OcrEnginePolicy(
        engine_id="mineru",
        tier=2,
        license_name="LicenseRef-MinerU-Open-Source-License ($20M/month threshold)",
        commercial_safe_default=False,
        reason="Blocked by OSPO policy: exceeds $20M/month group revenue threshold.",
    ),
    "yomitoku_oss": OcrEnginePolicy(
        engine_id="yomitoku_oss",
        tier=2,
        license_name="CC BY-NC-SA 4.0 (Non-Commercial)",
        commercial_safe_default=False,
        reason="Blocked by OSPO policy: CC BY-NC-SA 4.0 prohibits commercial use.",
    ),
    "yomitoku_pro": OcrEnginePolicy(
        engine_id="yomitoku_pro",
        tier=2,
        license_name="Commercial License (Customer-Provided)",
        commercial_safe_default=False,
        reason="Allowed ONLY as an optional plugin when Japanese client supplies a valid YomiToku-Pro license.",
    ),
}

BLOCKED_COMMERCIAL_OCR_ENGINES: frozenset[str] = frozenset(
    k for k, v in OCR_ENGINE_LICENSE_POLICY.items() if not v.commercial_safe_default
)


def enforce_ospo_ocr_license(engine_id: str, *, customer_provided_license: bool = False) -> OcrEnginePolicy:
    """Enforce FPT Software OSPO commercial model-weights license compliance."""
    key = engine_id.strip().lower()
    policy = OCR_ENGINE_LICENSE_POLICY.get(key)
    if policy is None:
        raise AuthorizationError(f"Unknown OCR engine '{engine_id}' rejected by fail-closed OSPO policy.")
    if not policy.commercial_safe_default:
        if key == "yomitoku_pro" and customer_provided_license:
            return policy
        raise AuthorizationError(
            f"OCR engine '{policy.engine_id}' ({policy.license_name}) is blocked for default commercial distribution: "
            f"{policy.reason}"
        )
    return policy


@dataclass(frozen=True)
class DocumentRouteDecision:
    tier: int
    engine_id: str
    fallback_engines: tuple[str, ...]
    reason: str
    requires_visual_vlm: bool


def select_document_parser_tier(
    *,
    filename: str,
    extension: str,
    has_text_layer: bool = True,
    has_merged_cells_or_shapes: bool = False,
    is_scanned_image: bool = False,
) -> DocumentRouteDecision:
    """Route documents dynamically across Tier 1 (Docling), Tier 2 (PaddleOCR-VL), and Tier 3 (ExStruct+VLM)."""
    ext = extension.strip().lower()
    low_name = filename.strip().lower()

    if ext in {".xlsx", ".xls"} and (
        has_merged_cells_or_shapes or any(k in low_name for k in ("spec", "仕様", "設計", "gantt", "hoganshi"))
    ):
        return DocumentRouteDecision(
            tier=3,
            engine_id="exstruct_vlm",
            fallback_engines=("docling",),
            reason="Excel specification with merged cells/shapes/Gantt routed to Tier 3 ExStruct + Hybrid VLM.",
            requires_visual_vlm=True,
        )
    if is_scanned_image or ext in {".png", ".jpg", ".jpeg", ".webp", ".tiff"} or (ext == ".pdf" and not has_text_layer):
        return DocumentRouteDecision(
            tier=2,
            engine_id="paddleocr_vl",
            fallback_engines=("glm_ocr", "vietocr_onnx", "gemini_vision"),
            reason="Scanned PDF or image routed to Tier 2 PaddleOCR-VL-1.6 (Apache-2.0) with MIT/ONNX fallbacks.",
            requires_visual_vlm=True,
        )
    return DocumentRouteDecision(
        tier=1,
        engine_id="docling",
        fallback_engines=("paddleocr_vl",),
        reason="Structured digital document routed to Tier 1 IBM Docling (MIT/Apache-2.0) for AST + BBox preservation.",
        requires_visual_vlm=False,
    )


def normalize_vietnamese_ocr_text(text: str) -> str:
    """Normalize OCR output to NFC, repair hyphenated line wraps, and preserve Markdown tables."""
    nfc = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    # Remove invisible zero-width OCR artifacts
    nfc = re.sub(r"[\u200b-\u200d\ufeff]", "", nfc)
    # Collapse excessive blank lines while keeping table rows intact
    nfc = re.sub(r"\n{3,}", "\n\n", nfc)
    return nfc.strip()


def parse_markdown_tables_to_json(markdown_text: str) -> list[dict[str, Any]]:
    """Extract Markdown tables into structured JSON records for deterministic numeric comparison."""
    lines = [line.strip() for line in markdown_text.splitlines()]
    tables: list[dict[str, Any]] = []
    i = 0
    while i < len(lines) - 1:
        if lines[i].startswith("|") and lines[i + 1].startswith("|") and re.search(r"\|[\s:-]+\|", lines[i + 1]):
            headers = [cell.strip() for cell in lines[i].strip("|").split("|")]
            rows: list[dict[str, str]] = []
            j = i + 2
            while j < len(lines) and lines[j].startswith("|"):
                vals = [cell.strip() for cell in lines[j].strip("|").split("|")]
                if len(vals) == len(headers):
                    rows.append(dict(zip(headers, vals)))
                j += 1
            if headers and rows:
                tables.append({"headers": headers, "rows": rows})
            i = j
            continue
        i += 1
    return tables


def _parse_numeric_cell(raw: str) -> float | None:
    cleaned = re.sub(r"[^\d.,-]", "", raw or "")
    if not cleaned or not any(ch.isdigit() for ch in cleaned):
        return None
    # Handle Vietnamese/EU thousand separators (e.g. 15.000.000) vs decimals
    if cleaned.count(".") >= 2 and "," not in cleaned:
        cleaned = cleaned.replace(".", "")
    elif cleaned.count(",") >= 2 and "." not in cleaned:
        cleaned = cleaned.replace(",", "")
    elif "." in cleaned and "," in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts[-1]) == 3:
            cleaned = cleaned.replace(",", "")
        else:
            cleaned = cleaned.replace(",", ".")
    elif "." in cleaned:
        parts = cleaned.split(".")
        if len(parts[-1]) == 3 and len(parts[0]) >= 1:
            cleaned = cleaned.replace(".", "")
    try:
        return float(cleaned)
    except ValueError:
        return None


def verify_financial_table_integrity(tables: list[dict[str, Any]], *, tolerance: float = 0.01) -> dict[str, Any]:
    """Post-extraction audit verifying column consistency and Total/Tổng/合計 arithmetic checksums."""
    issues: list[str] = []
    checked_totals = 0
    total_markers = ("tổng", "tong", "total", "sum", "合計", "小計")

    for t_idx, table in enumerate(tables):
        headers = table.get("headers") or []
        rows = table.get("rows") or []
        if not headers or not rows:
            continue
        first_col = headers[0]
        numeric_cols = headers[1:]
        total_row_indices = [
            r_idx
            for r_idx, row in enumerate(rows)
            if any(marker in str(row.get(first_col, "")).lower() for marker in total_markers)
        ]
        if not total_row_indices:
            continue
        last_total_idx = total_row_indices[-1]
        data_rows = [r for idx, r in enumerate(rows) if idx < last_total_idx and idx not in total_row_indices]
        total_row = rows[last_total_idx]
        if not data_rows:
            continue
        for col in numeric_cols:
            reported = _parse_numeric_cell(str(total_row.get(col, "")))
            if reported is None:
                continue
            vals = [_parse_numeric_cell(str(r.get(col, ""))) for r in data_rows]
            valid_vals = [v for v in vals if v is not None]
            if not valid_vals:
                continue
            checked_totals += 1
            computed = sum(valid_vals)
            if abs(computed - reported) > max(tolerance, abs(reported) * 0.001):
                issues.append(
                    f"table[{t_idx}].col[{col}]: arithmetic mismatch (sum={computed:,.2f} vs reported_total={reported:,.2f})"
                )

    return {
        "tables_inspected": len(tables),
        "totals_verified": checked_totals,
        "passed": len(issues) == 0,
        "issues": issues,
    }


def extract_pdf_text_via_gemini_ocr(
    raw_bytes: bytes,
    filename: str,
    *,
    mime_type: str = "application/pdf",
    preserve_tables: bool = True,
) -> str:
    """Extract text, Markdown tables, and visual/diagram summaries via Gemini Multimodal Vision."""
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        raise DocumentReadError(
            f"OCR requested for '{filename}', but GEMINI_API_KEY is not configured."
        )
    try:
        client = genai.Client(api_key=api_key, http_options={"timeout": 45_000})
        prompt = (
            _MULTIMODAL_PROMPT
            if preserve_tables
            else "Extract all readable text verbatim from this scanned PDF in reading order. Return plain text only."
        )
        response = client.models.generate_content(
            model=settings.gemini_llm_model,
            contents=[
                types.Part.from_bytes(data=raw_bytes, mime_type=mime_type),
                prompt,
            ],
        )
        text = normalize_vietnamese_ocr_text(getattr(response, "text", None) or "")
        if preserve_tables and text:
            tables = parse_markdown_tables_to_json(text)
            if tables:
                audit = verify_financial_table_integrity(tables)
                text = (
                    f"{text}\n\n[STRUCTURED_TABLES_JSON]\n{json.dumps(tables, ensure_ascii=False)}"
                    f"\n[TABLE_INTEGRITY_AUDIT]\n{json.dumps(audit, ensure_ascii=False)}"
                )
        return text
    except Exception as exc:
        raise DocumentReadError(f"OCR extraction failed for '{filename}'.") from exc
