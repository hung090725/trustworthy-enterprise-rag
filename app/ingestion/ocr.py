"""Multimodal Document Intelligence & OCR using Gemini Vision (tables, charts, contracts, scanned PDFs)."""

import json
import re
from typing import Any

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.exceptions import DocumentReadError

_MULTIMODAL_PROMPT = (
    "Extract all content verbatim in reading order from this document. "
    "For any tables, preserve them as clean Markdown tables with exact numbers and headers. "
    "For charts, diagrams, or invoices/contracts, also include a concise structured summary of key metrics, "
    "entities, dates, and amounts so downstream QA can calculate accurately."
)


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
        text = (getattr(response, "text", None) or "").strip()
        if preserve_tables and text:
            tables = parse_markdown_tables_to_json(text)
            if tables:
                text = f"{text}\n\n[STRUCTURED_TABLES_JSON]\n{json.dumps(tables, ensure_ascii=False)}"
        return text
    except Exception as exc:
        raise DocumentReadError(f"OCR extraction failed for '{filename}'.") from exc
