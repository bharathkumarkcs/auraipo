"""Application error codes and exception types (Spec Annex E.3)."""

from __future__ import annotations

from typing import Any

ERROR_HTTP_STATUS: dict[str, int] = {
    "AUTH_REQUIRED": 401,
    "AUTH_FAILED": 401,
    "AUTH_INVALID": 401,
    "AUTH_EXPIRED": 401,
    "ACCOUNT_LOCKED": 423,
    "VALIDATION_ERROR": 422,
    "REASON_REQUIRED": 422,
    "SELF_APPROVAL": 403,
    "ROLE_FORBIDDEN": 403,
    "AI_ACTOR_FORBIDDEN": 403,
    "PUBLIC_MODE_READ_ONLY": 403,
    "UPLOAD_CODE_REQUIRED": 403,
    "SPEND_CAP_EXCEEDED": 429,
    "GATE_OPEN": 409,
    "STATE_INVALID": 409,
    "STALE_INPUT": 409,
    "POLICY_NOT_APPROVED": 409,
    "UNIT_UNKNOWN": 409,
    "NOT_FOUND": 404,
    "FILE_REJECTED": 400,
    "DUPLICATE": 200,
    "PROVIDER_UNAVAILABLE": 200,
    "TWIN_MISMATCH": 409,
    "CROSSCHECK_FAILED": 409,
    "RATE_LIMITED": 429,
    "INTERNAL": 500,
}


class AppError(Exception):
    """Typed domain/API error mapped to Annex E.3 error codes."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        http_status: int | None = None,
        ref: str = "",
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = (
            http_status if http_status is not None else ERROR_HTTP_STATUS.get(code, 500)
        )
        self.ref = ref
        self.details = details or {}
