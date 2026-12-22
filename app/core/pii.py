"""Vietnamese & Enterprise PII detection, masking, and Reversible Tokenization (Law 91/2025/QH15 ready)."""

from __future__ import annotations

import re

_API_KEY_RE = re.compile(
    r"\b(?:sk-[A-Za-z0-9_-]{16,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}|"
    r"fpt_[A-Za-z0-9_-]{16,}|rag_live_[A-Za-z0-9_-]{16,})\b"
)
_PROJECT_CODE_RE = re.compile(r"\b(?:ODC|PRJ)-[A-Z0-9]{2,}(?:-[A-Z0-9]{2,})+\b")
_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_VN_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+84|84|0)[\s.-]?(?:3|5|7|8|9)(?:[\s.-]?\d){8}(?!\d)"
)
_VN_CCCD_RE = re.compile(r"(?<!\d)0(?:0[1-9]|[1-9]\d)\d{9}(?!\d)")
_VN_MST_RE = re.compile(
    r"(?:(?:MST|mã\s*số\s*thuế|tax\s*(?:id|code))\s*[:#-]?\s*)(\d{10}(?:-\d{3})?)\b",
    re.IGNORECASE,
)
_BANK_ACCT_RE = re.compile(
    r"(?:(?:STK|số\s*tài\s*khoản|tài\s*khoản|account\s*(?:no|number)?)\s*[:#-]?\s*)(\d{8,16})\b",
    re.IGNORECASE,
)
_CARD_CAND_RE = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_VN_TITLE_NAME_RE = re.compile(
    r"\b(?:Ông|Bà|Anh|Chị|Mr\.?|Ms\.?|Mrs\.?)\s+([A-ZÀ-Ỹ][a-zà-ỹ]+(?:\s+[A-ZÀ-Ỹ][a-zà-ỹ]+){1,3})\b"
)
_CONTRACT_VALUE_RE = re.compile(
    r"\b\d+(?:[.,]\d+)?\s*(?:tỷ|triệu|nghìn|ngàn|USD|VND|EUR|\$)(?:\s*(?:đồng|VND|USD))?\b",
    re.IGNORECASE,
)


def _passes_luhn(digits: str) -> bool:
    if not (13 <= len(digits) <= 19) or not digits.isdigit():
        return False
    total = 0
    for idx, ch in enumerate(reversed(digits)):
        n = int(ch)
        if idx % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def mask_pii(text: str, *, preserve_domain: bool = False) -> str:
    """Mask API keys, ODC/project codes, emails, VN phone numbers, 12-digit CCCD, MST, bank accounts, and Luhn-valid payment cards."""
    if not text:
        return text

    def _mask_email(match: re.Match[str]) -> str:
        raw = match.group(0)
        if preserve_domain:
            local, domain = raw.split("@", 1)
            prefix = local[:2] if len(local) > 2 else "*"
            return f"{prefix}***@{domain}"
        return "[REDACTED_EMAIL]"

    def _mask_card(match: re.Match[str]) -> str:
        raw = match.group(0)
        digits = re.sub(r"\D", "", raw)
        return "[REDACTED_CARD]" if _passes_luhn(digits) else raw

    masked = _API_KEY_RE.sub("[REDACTED_API_KEY]", text)
    masked = _PROJECT_CODE_RE.sub("[REDACTED_PROJECT_CODE]", masked)
    masked = _EMAIL_RE.sub(_mask_email, masked)
    masked = _VN_MST_RE.sub(lambda m: m.group(0).replace(m.group(1), "[REDACTED_TAX_ID]"), masked)
    masked = _BANK_ACCT_RE.sub(lambda m: m.group(0).replace(m.group(1), "[REDACTED_BANK_ACCOUNT]"), masked)
    masked = _VN_CCCD_RE.sub("[REDACTED_NATIONAL_ID]", masked)
    masked = _VN_PHONE_RE.sub("[REDACTED_PHONE]", masked)
    masked = _CARD_CAND_RE.sub(_mask_card, masked)
    return masked


class ReversiblePiiTokenizer:
    """Session-scoped Proxy DLP replacing sensitive VN/enterprise entities with deterministic tokens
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
        out = _API_KEY_RE.sub(lambda m: self._token_for("API_KEY", m.group(0)), out)
        out = _PROJECT_CODE_RE.sub(lambda m: self._token_for("PROJECT_CODE", m.group(0)), out)
        out = _VN_TITLE_NAME_RE.sub(
            lambda m: m.group(0).replace(m.group(1), self._token_for("PERSON", m.group(1))),
            out,
        )
        out = _EMAIL_RE.sub(lambda m: self._token_for("EMAIL", m.group(0)), out)
        out = _VN_MST_RE.sub(
            lambda m: m.group(0).replace(m.group(1), self._token_for("TAX_ID", m.group(1))),
            out,
        )
        out = _BANK_ACCT_RE.sub(
            lambda m: m.group(0).replace(m.group(1), self._token_for("BANK_ACCT", m.group(1))),
            out,
        )
        out = _VN_CCCD_RE.sub(lambda m: self._token_for("ID", m.group(0)), out)
        out = _VN_PHONE_RE.sub(lambda m: self._token_for("PHONE", m.group(0)), out)
        out = _CARD_CAND_RE.sub(
            lambda m: self._token_for("CARD", m.group(0)) if _passes_luhn(re.sub(r"\D", "", m.group(0))) else m.group(0),
            out,
        )
        out = _CONTRACT_VALUE_RE.sub(lambda m: self._token_for("VALUE", m.group(0)), out)
        return out

    def detokenize(self, text: str) -> str:
        if not text:
            return text
        out = text
        for tok, orig in self._reverse.items():
            out = out.replace(tok, orig)
        return out

    def stats(self) -> dict[str, int]:
        return dict(self._counters)
