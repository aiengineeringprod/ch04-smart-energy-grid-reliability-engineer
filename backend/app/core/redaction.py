"""Redaction of personal, financial, health and credential data before logs or audit storage."""

from __future__ import annotations

import re
from typing import Any

REDACTED = "[REDACTED]"
SENSITIVE_KEY = re.compile(
    r"(password|passwd|secret|token|api[_-]?key|authorization|credential|ssn|social|"
    r"card|iban|account_number|patient|diagnosis|health|dob|birth|email|phone|address)",
    re.IGNORECASE,
)
BEARER = re.compile(r"Bearer\s+[A-Za-z0-9._\-]+", re.IGNORECASE)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return redact_mapping(value)
    if isinstance(value, list):
        return [redact_value(v) for v in value]
    if isinstance(value, str):
        return EMAIL.sub(REDACTED, BEARER.sub(f"Bearer {REDACTED}", value))
    return value


def redact_mapping(data: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in data.items():
        if SENSITIVE_KEY.search(str(key)):
            out[key] = REDACTED
        else:
            out[key] = redact_value(value)
    return out
