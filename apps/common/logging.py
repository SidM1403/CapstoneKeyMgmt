"""Structured JSON logging and sensitive data scrubbing."""

import json
import logging
import re
from datetime import UTC, datetime

SENSITIVE_KEYS = {"password", "token", "secret", "authorization", "cookie", "api_key", "email"}
EMAIL_PATTERN = re.compile(r"[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+")


class SensitiveDataFilter(logging.Filter):
    """Redacts email addresses and sensitive keys from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", record.msg)
        if isinstance(record.args, dict):
            record.args = {
                k: "[REDACTED]" if str(k).lower() in SENSITIVE_KEYS else v
                for k, v in record.args.items()
            }
        return True


class JsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON for log aggregators."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)
