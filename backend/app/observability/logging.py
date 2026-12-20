"""Structured JSON logging with request/deal context and secret redaction (Spec Annex I.4)."""

from __future__ import annotations

import contextvars
import datetime as dt
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

_REQUEST_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar("request_id", default=None)
_DEAL_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar("deal_id", default=None)
_USER_ID: contextvars.ContextVar[str | None] = contextvars.ContextVar("user_id", default=None)
_MODULE: contextvars.ContextVar[str | None] = contextvars.ContextVar("module", default=None)

_SECRET_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9_\-]{8,}|AIza[0-9A-Za-z_\-]{12,}|ghp_[A-Za-z0-9]{12,}|"
    r"AKIA[0-9A-Z]{12,}|Bearer\s+[A-Za-z0-9._\-]{12,}|Basic\s+[A-Za-z0-9+/=]{8,})"
)
_KV_SECRET_PATTERN = re.compile(
    r"\b(api[_-]?key|secret(?:_master_key)?|password|passwd|token)\s*([:=])\s*['\"]?([^\s,'\";]+)['\"]?",
    re.IGNORECASE,
)
_PAN_PATTERN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_AADHAAR_PATTERN = re.compile(r"\b[2-9][0-9]{3}[\s-]?[0-9]{4}[\s-]?[0-9]{4}\b")
_EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def redact_secrets(text: str) -> str:
    """Redact API keys, credentials, bearer tokens, and personal data (PAN/Aadhaar/email)."""
    redacted = _SECRET_PATTERN.sub("[REDACTED]", text)
    redacted = _KV_SECRET_PATTERN.sub(r"\1\2[REDACTED]", redacted)
    redacted = _PAN_PATTERN.sub("[REDACTED]", redacted)
    redacted = _AADHAAR_PATTERN.sub("[REDACTED]", redacted)
    return _EMAIL_PATTERN.sub("[REDACTED]", redacted)


@dataclass
class LogContextHandle:
    """Token bundle to reset logging context variables cleanly."""

    req_tok: contextvars.Token[str | None]
    deal_tok: contextvars.Token[str | None]
    user_tok: contextvars.Token[str | None]
    mod_tok: contextvars.Token[str | None]

    def reset(self) -> None:
        _REQUEST_ID.reset(self.req_tok)
        _DEAL_ID.reset(self.deal_tok)
        _USER_ID.reset(self.user_tok)
        _MODULE.reset(self.mod_tok)


def set_log_context(
    *,
    request_id: str | None = None,
    deal_id: str | None = None,
    user_id: str | None = None,
    module: str | None = None,
) -> LogContextHandle:
    """Bind request/deal/user context for structured logs."""
    return LogContextHandle(
        req_tok=_REQUEST_ID.set(request_id),
        deal_tok=_DEAL_ID.set(deal_id),
        user_tok=_USER_ID.set(user_id),
        mod_tok=_MODULE.set(module),
    )


def get_request_id() -> str | None:
    """Return the active request_id from contextvars."""
    return _REQUEST_ID.get()


class JsonLogFormatter(logging.Formatter):
    """Emit structured UTF-8 JSON log lines without secrets or document text."""

    def format(self, record: logging.LogRecord) -> str:
        ts = dt.datetime.fromtimestamp(record.created, tz=dt.UTC)
        payload: dict[str, Any] = {
            "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ts.microsecond // 1000:03d}Z",
            "level": record.levelname,
            "logger": record.name,
            "message": redact_secrets(record.getMessage()),
            "request_id": _REQUEST_ID.get(),
            "deal_id": _DEAL_ID.get(),
            "user_id": _USER_ID.get(),
            "module": _MODULE.get() or record.module,
        }
        return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
