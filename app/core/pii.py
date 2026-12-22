"""PII detection & masking utilities for safe logging, audit trails, and privacy protection."""

import re

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_VN_PHONE_RE = re.compile(r"(?<!\d)(?:\+84|0)(?:3|5|7|8|9)\d{8}(?!\d)")
_VN_CCCD_RE = re.compile(r"(?<!\d)\d{12}(?!\d)")
_CONTRACT_VALUE_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:tỷ|triệu|nghìn|ngàn|USD|VND|EUR|\$)(?:\s*(?:đồng|VND|USD))?\b",
    re.IGNORECASE,
)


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


class ReversiblePiiTokenizer:
    """Session-scoped Proxy DLP replacing sensitive entities with deterministic placeholders
    before calling Cloud LLMs, and restoring original values only for authorized callers."""

    def __init__(self) -> None:
        self._forward: dict[str, str] = {}
        self._reverse: dict[str, str] = {}
        self._counters: dict[str, int] = {}

    def _token_for(self, category: str, raw_value: str) -> str:
        if raw_value in self._forward:
            return self._forward[raw_value]
        idx = self._counters.get(category, 0) + 1
        self._counters[category] = idx
        tok = f"[{category}_{idx:02d}]"
        self._forward[raw_value] = tok
        self._reverse[tok] = raw_value
        return tok

    def tokenize(self, text: str, *, custom_entities: tuple[str, ...] = ()) -> str:
        if not text:
            return text
        out = text
        for ent in custom_entities:
            if ent and ent in out:
                out = out.replace(ent, self._token_for("PERSON", ent))
        out = _EMAIL_RE.sub(lambda m: self._token_for("EMAIL", m.group(0)), out)
        out = _VN_PHONE_RE.sub(lambda m: self._token_for("PHONE", m.group(0)), out)
        out = _VN_CCCD_RE.sub(lambda m: self._token_for("ID", m.group(0)), out)
        out = _CONTRACT_VALUE_RE.sub(lambda m: self._token_for("VALUE", m.group(0)), out)
        return out

    def detokenize(self, text: str) -> str:
        if not text:
            return text
        out = text
        for tok, orig in self._reverse.items():
            out = out.replace(tok, orig)
        return out
