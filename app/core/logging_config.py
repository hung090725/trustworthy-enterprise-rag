"""Structured JSON logging with automatic PII and credential redaction."""

from datetime import datetime, timezone
import json
import logging

from app.core.pii import mask_pii
from app.rag.evidence_first import redact_sensitive_output


class PiiRedactingJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON while scrubbing PII and secrets."""

    def format(self, record: logging.LogRecord) -> str:
        raw_message = record.getMessage()
        safe_message = mask_pii(redact_sensitive_output(raw_message))
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": safe_message,
        }
        if hasattr(record, "request_id"):
            payload["request_id"] = str(getattr(record, "request_id"))
        return json.dumps(payload, ensure_ascii=False)
