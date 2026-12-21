"""PII detection & masking utilities for safe logging, audit trails, and privacy protection."""

import re

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_VN_PHONE_RE = re.compile(r"(?<!\d)(?:\+84|0)(?:3|5|7|8|9)\d{8}(?!\d)")
_VN_CCCD_RE = re.compile(r"(?<!\d)\d{12}(?!\d)")


def mask_pii(text: str, *, preserve_domain: bool = False) -> str:
    """Mask personal emails, Vietnamese phone numbers, and 12-digit national IDs (CCCD)."""
    if not text:
        return text

    def _mask_email(match: re.Match[str]) -> str:
        raw = match.group(0)
        if preserve_domain:
            local, domain = raw.split("@", 1)
            prefix = local[:2] if len(local) > 2 else "*"
            return f"{prefix}***@{domain}"
        return "[REDACTED_EMAIL]"

    masked = _EMAIL_RE.sub(_mask_email, text)
    masked = _VN_PHONE_RE.sub("[REDACTED_PHONE]", masked)
    masked = _VN_CCCD_RE.sub("[REDACTED_NATIONAL_ID]", masked)
    return masked
