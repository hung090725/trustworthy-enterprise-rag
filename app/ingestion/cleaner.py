"""Text cleaning and normalization utilities preserving Vietnamese characters."""

import re
import unicodedata

# Collapse consecutive horizontal whitespace (spaces/tabs/non-breaking spaces) on a line
_HORIZONTAL_WS_RE = re.compile(r"[ \t\u00a0]+")
# Limit consecutive blank lines to at most one blank line between paragraphs
_EXCESS_NEWLINES_RE = re.compile(r"\n{3,}")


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
