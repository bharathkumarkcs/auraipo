"""Classify provider failures into the Spec 10.3 classes.

The mapping is derived from recorded fixtures (tests/unit/llm/fixtures/provider_errors).
Quota is told apart from a plain 429 by the message text, because providers share status 429.
"""

from __future__ import annotations

import re

from app.llm.contracts import ErrorClass, ProviderError

_QUOTA_PATTERNS = re.compile(
    r"insufficient[_ ]quota|exceeded your current quota|credit balance is too low"
    r"|billing|resource_exhausted.*quota|quota.*(exceeded|exhausted)|payment required"
    r"|plans and billing",
    re.IGNORECASE,
)
_BAD_KEY_PATTERNS = re.compile(
    r"invalid[ _]api[ _]key|invalid x-api-key|incorrect api key|api key not valid"
    r"|authentication[_ ]error|unauthori[sz]ed|permission[_ ]denied",
    re.IGNORECASE,
)
_TRANSIENT_TYPES = re.compile(
    r"timeout|connection|serviceunavailable|internalservererror|apierror|overloaded",
    re.IGNORECASE,
)


def classify_error(error: ProviderError) -> ErrorClass:
    """Return the class of a provider failure. Never raises."""
    status = error.status_code
    text = f"{error.message} {error.error_type}"
    if status == 401:
        return ErrorClass.BAD_KEY
    if status == 402 or _QUOTA_PATTERNS.search(text):
        return ErrorClass.QUOTA
    if _BAD_KEY_PATTERNS.search(text):
        return ErrorClass.BAD_KEY
    if status == 429:
        return ErrorClass.RATE_LIMIT
    if error.timed_out or (status is not None and 500 <= status <= 599):
        return ErrorClass.TRANSIENT
    if status is None and _TRANSIENT_TYPES.search(text):
        return ErrorClass.TRANSIENT
    return ErrorClass.UNKNOWN


def from_litellm_exception(exc: BaseException) -> ProviderError:
    """Convert a LiteLLM / SDK exception into a ProviderError without importing litellm."""
    status = getattr(exc, "status_code", None)
    name = type(exc).__name__
    message = str(exc)
    timed_out = "timeout" in name.lower()
    return ProviderError(
        message,
        status_code=status if isinstance(status, int) else None,
        error_type=name,
        timed_out=timed_out,
    )
