"""Structured JSON logging with automatic PII, JWT, password, and credential redaction."""

from datetime import datetime, timezone
import json
import logging
import re

from app.core.pii import mask_pii
from app.rag.evidence_first import redact_sensitive_output

_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")
_PASSWORD_KV_RE = re.compile(r"(?i)(password|passwd|secret|access_token|refresh_token)\s*[=:]\s*\S+")


def sanitize_log_text(text: str) -> str:
    """Scrub passwords, JWT tokens, API keys, DB URLs, and PII from log strings."""
    cleaned = mask_pii(redact_sensitive_output(text))
    cleaned = _JWT_RE.sub("[REDACTED_JWT]", cleaned)
    cleaned = _PASSWORD_KV_RE.sub(lambda m: f"{m.group(1)}=[REDACTED]", cleaned)
    return cleaned


class PiiRedactingJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON while scrubbing PII and secrets."""

    def format(self, record: logging.LogRecord) -> str:
        raw_message = record.getMessage()
        safe_message = sanitize_log_text(raw_message)
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": safe_message,
        }
        if hasattr(record, "request_id"):
            payload["request_id"] = str(getattr(record, "request_id"))
        if hasattr(record, "correlation_id"):
            payload["correlation_id"] = str(getattr(record, "correlation_id"))
        return json.dumps(payload, ensure_ascii=False)
