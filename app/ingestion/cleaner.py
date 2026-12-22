"""Text cleaning and normalization utilities preserving Vietnamese, English, and Japanese scripts."""

from __future__ import annotations

import re
import unicodedata

# Collapse consecutive horizontal whitespace (spaces/tabs/non-breaking spaces) on a line
_HORIZONTAL_WS_RE = re.compile(r"[ \t\u00a0]+")
# Limit consecutive blank lines to at most one blank line between paragraphs
_EXCESS_NEWLINES_RE = re.compile(r"\n{3,}")
# Zero-width & Bidi override characters (Trojan Source / steganographic injection vectors)
_INVISIBLE_CONTROL_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
# Full-width ASCII digits/letters/punctuation often emitted by Japanese Excel/PDF specs
_FULLWIDTH_ASCII_TRANS = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ，．：；％（）",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz,.:;%()",
)


def clean_text(text: str) -> str:
    """Normalize whitespace and line breaks without altering meaningful Vietnamese text.

    Steps:
    1. Normalize Unicode to NFC so Vietnamese diacritics stay consistent.
    2. Normalize CRLF/CR line endings to LF.
    3. Collapse redundant spaces/tabs per line and trim line edges.
    4. Collapse 3+ consecutive newlines down to a single blank line separator.
    5. Strip leading and trailing whitespace across the entire document.
    """
    if not text:
        return ""

    normalized = unicodedata.normalize("NFC", text)
    normalized = normalized.replace("\r\n", "\n").replace("\r", "\n")

    cleaned_lines = [_HORIZONTAL_WS_RE.sub(" ", line).strip() for line in normalized.split("\n")]
    joined = "\n".join(cleaned_lines)
    joined = _EXCESS_NEWLINES_RE.sub("\n\n", joined)

    return joined.strip()


def clean_enterprise_document_text(
    text: str,
    *,
    normalize_fullwidth_jp: bool = True,
    strip_invisible_controls: bool = True,
) -> str:
    """Hardened VI/EN/JA cleaner removing Bidi/zero-width injection controls while preserving Markdown tables."""
    if not text:
        return ""
    out = unicodedata.normalize("NFC", text)
    if strip_invisible_controls:
        out = _INVISIBLE_CONTROL_RE.sub("", out)
    if normalize_fullwidth_jp:
        out = out.translate(_FULLWIDTH_ASCII_TRANS)
    return clean_text(out)
