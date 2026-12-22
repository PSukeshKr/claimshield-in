"""Structured JSON logging with request-ID correlation and PII HMAC scrubbing."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
_SCRUB_KEYS = frozenset({"patient_ref", "abha_id", "policy_number", "phone", "email", "name"})


def tokenize_pii(value: str, secret_key: str) -> str:
    """Return deterministic HMAC-SHA256 token so logs correlate without exposing PII."""
    digest = hmac.new(secret_key.encode("utf-8"), value.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"tok_{digest[:12]}"


class JsonFormatter(logging.Formatter):
    """JSON log formatter that automatically tokenizes sensitive keys."""

    def __init__(self, pii_hmac_key: str) -> None:
        super().__init__()
        self._key = pii_hmac_key

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get(),
            "msg": record.getMessage(),
        }
        extra = getattr(record, "fields", None)
        if isinstance(extra, dict):
            for key, val in extra.items():
                if key in _SCRUB_KEYS and isinstance(val, str):
                    payload[key] = tokenize_pii(val, self._key)
                else:
                    payload[key] = val
        return json.dumps(payload, default=str)


def configure_logging(level: str, pii_hmac_key: str) -> logging.Logger:
    """Configure the ClaimShield JSON logger idempotently."""
    logger = logging.getLogger("claimshield")
    logger.setLevel(level)
    logger.handlers.clear()
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter(pii_hmac_key))
    logger.addHandler(handler)
    logger.propagate = False
    return logger
