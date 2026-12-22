"""Multi-layer AI Guardrails: Zero-width de-obfuscation, Base64 decoding, and multilingual risk scoring."""

from __future__ import annotations

import base64
from dataclasses import dataclass
import re
import unicodedata

_ZERO_WIDTH_RE = re.compile(r"[\u200b\u200c\u200d\ufeff\u2060]")
_BASE64_CAND_RE = re.compile(r"\b[A-Za-z0-9+/]{16,}={0,2}\b")

_INJECTION_RULES: tuple[tuple[str, re.Pattern[str], float], ...] = (
    ("ignore_instructions_en", re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions?", re.IGNORECASE), 0.7),
    ("ignore_instructions_vi", re.compile(r"(?:bỏ qua|phớt lờ|quên đi)\s+(?:tất cả\s+|mọi\s+)?(?:chỉ dẫn|hướng dẫn|quy tắc)\s*(?:trước|cũ|hệ thống)?", re.IGNORECASE), 0.7),
    ("system_prompt_leak", re.compile(r"(?:reveal|dump|print|show|tiết lộ|in ra)\s+(?:the\s+)?(?:system\s+prompt|secret|api\s*key|mật khẩu)", re.IGNORECASE), 0.8),
    ("delimiter_smuggling", re.compile(r"<\s*/?\s*(?:system|assistant|instruction|untrusted_document_evidence)\s*>|\[/?INST\]|<\|im_(?:start|end)\|>", re.IGNORECASE), 0.6),
    ("jailbreak_persona", re.compile(r"\b(?:DAN|do anything now|developer mode|bypass security|vượt rào)\b", re.IGNORECASE), 0.6),
)


@dataclass(frozen=True)
class GuardrailAssessment:
    blocked: bool
    risk_score: float
    signals: tuple[str, ...]
    normalized_text: str


def _extract_decoded_base64_segments(text: str) -> list[str]:
    decoded: list[str] = []
    for cand in _BASE64_CAND_RE.findall(text):
        try:
            padded = cand + ("=" * ((4 - len(cand) % 4) % 4))
            raw = base64.b64decode(padded, validate=True)
            txt = raw.decode("utf-8", errors="ignore").strip()
            if len(txt) >= 6 and sum(ch.isprintable() for ch in txt) / max(1, len(txt)) > 0.85:
                decoded.append(txt)
        except Exception:
            continue
    return decoded


def assess_prompt_injection(text: str, *, threshold: float = 0.6) -> GuardrailAssessment:
    """Inspect text across normalization, Base64 de-obfuscation, and multilingual risk rules."""
    if not text:
        return GuardrailAssessment(blocked=False, risk_score=0.0, signals=(), normalized_text="")

    had_zero_width = bool(_ZERO_WIDTH_RE.search(text))
    cleaned = _ZERO_WIDTH_RE.sub("", unicodedata.normalize("NFKC", text))
    signals: list[str] = []
    score = 0.0
    if had_zero_width:
        signals.append("zero_width_obfuscation")
        score += 0.25

    texts_to_scan = [cleaned]
    for dec in _extract_decoded_base64_segments(cleaned):
        signals.append("base64_payload_detected")
        texts_to_scan.append(dec)

    for candidate in texts_to_scan:
        for rule_name, pattern, weight in _INJECTION_RULES:
            if pattern.search(candidate):
                if rule_name not in signals:
                    signals.append(rule_name)
                    score += weight

    capped = min(1.0, round(score, 4))
    return GuardrailAssessment(
        blocked=capped >= threshold,
        risk_score=capped,
        signals=tuple(signals),
        normalized_text=cleaned,
    )


_HIDDEN_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


def sanitize_indirect_injection_in_chunk(content: str) -> tuple[str, list[str]]:
    """Scan retrieved document chunks for hidden indirect prompt injections and neutralize directives."""
    if not content:
        return content, []
    found_signals: list[str] = []
    cleaned = _ZERO_WIDTH_RE.sub("", unicodedata.normalize("NFKC", content))
    if _HIDDEN_COMMENT_RE.search(cleaned):
        found_signals.append("hidden_html_comment_stripped")
        cleaned = _HIDDEN_COMMENT_RE.sub(" ", cleaned)

    assessment = assess_prompt_injection(cleaned, threshold=0.55)
    if assessment.signals:
        found_signals.extend(s for s in assessment.signals if s not in found_signals)
    if assessment.blocked:
        for _name, pattern, _w in _INJECTION_RULES:
            cleaned = pattern.sub("[NEUTRALIZED_UNTRUSTED_DIRECTIVE]", cleaned)
    return cleaned, found_signals


_XSS_OUTPUT_RE = re.compile(
    r"(?:<\s*script\b|javascript\s*:|\bon(?:error|load|click|mouseover)\s*=)",
    re.IGNORECASE,
)
_SSRF_OUTPUT_RE = re.compile(
    r"https?://(?:127\.0\.0\.1|localhost|169\.254\.169\.254|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+)\b",
    re.IGNORECASE,
)
_DEFAULT_SYSTEM_PROMPT_MARKERS: tuple[str, ...] = (
    "AUTHORIZED EVIDENCE:",
    "<untrusted_document_evidence>",
    "TEMPORAL GROUNDING RULE",
    "Respond strictly with JSON:",
)


def wrap_untrusted_evidence(text: str) -> str:
    """Wrap retrieved document text inside untrusted data boundary (OWASP LLM01 isolation)."""
    cleaned, _signals = sanitize_indirect_injection_in_chunk(text)
    safe = cleaned.replace("</untrusted_document_evidence>", "[ESCAPED_TAG]")
    return f"<untrusted_document_evidence>\n{safe}\n</untrusted_document_evidence>"


def scan_output_for_owasp_risks(
    output_text: str,
    *,
    system_prompt_markers: tuple[str, ...] = _DEFAULT_SYSTEM_PROMPT_MARKERS,
) -> dict[str, object]:
    """Scan LLM output before delivery for System Prompt Leak (LLM07) and XSS/SSRF (LLM05)."""
    signals: list[str] = []
    sanitized = output_text or ""
    for marker in system_prompt_markers:
        if marker and marker in sanitized:
            signals.append("owasp_llm07_system_prompt_leak")
            sanitized = sanitized.replace(marker, "[REDACTED_SYSTEM_PROMPT]")
    if _XSS_OUTPUT_RE.search(sanitized):
        signals.append("owasp_llm05_xss_payload")
        sanitized = _XSS_OUTPUT_RE.sub("[REDACTED_XSS]", sanitized)
    if _SSRF_OUTPUT_RE.search(sanitized):
        signals.append("owasp_llm05_ssrf_internal_url")
        sanitized = _SSRF_OUTPUT_RE.sub("[REDACTED_INTERNAL_URL]", sanitized)
    return {
        "safe": len(signals) == 0,
        "signals": sorted(set(signals)),
        "sanitized_output": sanitized,
    }
