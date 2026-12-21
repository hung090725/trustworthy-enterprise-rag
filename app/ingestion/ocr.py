"""Optional OCR extension for scanned PDFs using Gemini Multimodal Vision (google-genai)."""

from google import genai
from google.genai import types

from app.core.config import settings
from app.core.exceptions import DocumentReadError


def extract_pdf_text_via_gemini_ocr(raw_bytes: bytes, filename: str) -> str:
    """Extract text from a scanned PDF via Gemini Vision API when GEMINI_API_KEY is configured."""
    api_key = settings.gemini_api_key.strip()
    if not api_key:
        raise DocumentReadError(
            f"OCR requested for scanned PDF '{filename}', but GEMINI_API_KEY is not configured."
        )
    try:
        client = genai.Client(api_key=api_key, http_options={"timeout": 45_000})
        response = client.models.generate_content(
            model=settings.gemini_llm_model,
            contents=[
                types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"),
                "Extract all readable text verbatim from this scanned PDF in reading order. Return plain text only.",
            ],
        )
        return (getattr(response, "text", None) or "").strip()
    except Exception as exc:
        raise DocumentReadError(f"OCR extraction failed for PDF '{filename}'.") from exc
