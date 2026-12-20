"""T-AIR-01..15: provider error fixtures map to the Spec 10.3 classes and states (AC-AI-2)."""

from __future__ import annotations

from typing import Any

import pytest
from app.llm.contracts import ErrorClass, ProviderState
from app.llm.errors import classify_error, from_litellm_exception
from app.llm.health import FailoverSettings, ProviderHealth
from tests.unit.llm.fakes import error_from_fixture, load_error_fixtures

FIXTURES = load_error_fixtures()
STATE_AFTER_FIRST_FAILURE = {
    ErrorClass.BAD_KEY: ProviderState.DOWN,
    ErrorClass.QUOTA: ProviderState.QUOTA_OUT,
    ErrorClass.RATE_LIMIT: ProviderState.DEGRADED,
    ErrorClass.TRANSIENT: ProviderState.DEGRADED,
    ErrorClass.UNKNOWN: ProviderState.DEGRADED,
}


@pytest.mark.unit
@pytest.mark.parametrize(
    "fx",
    [pytest.param(fx, id=f"T-AIR-{i:02d}-{fx['id']}") for i, fx in enumerate(FIXTURES, start=1)],
)
def test_fixture_is_classified_and_moves_provider_to_expected_state(
    fx: dict[str, Any],
) -> None:
    error = error_from_fixture(fx)

    error_class = classify_error(error)
    health = ProviderHealth("p", FailoverSettings(), lambda: 0.0)
    health.record_failure(error_class, error.message)

    assert error_class.value == fx["expect_class"]
    assert health.state.value == fx["expect_state"]
    assert STATE_AFTER_FIRST_FAILURE[error_class] is health.state


@pytest.mark.unit
def test_quota_message_on_429_is_never_treated_as_plain_rate_limit() -> None:
    """T-AIR-16 429 with a quota message must switch at once, not retry."""
    plain = next(f for f in FIXTURES if f["id"] == "openai_rate_limit")
    quota = next(f for f in FIXTURES if f["id"] == "openai_quota")

    assert classify_error(error_from_fixture(plain)) is ErrorClass.RATE_LIMIT
    assert classify_error(error_from_fixture(quota)) is ErrorClass.QUOTA


@pytest.mark.unit
def test_litellm_style_exception_is_converted_without_importing_litellm() -> None:
    """T-AIR-17 exception shape (status_code attribute, class name) maps to ProviderError."""

    class RateLimitError(Exception):
        status_code = 429

    class Timeout(Exception):
        pass

    converted = from_litellm_exception(RateLimitError("slow down"))
    timed = from_litellm_exception(Timeout("t"))

    assert converted.status_code == 429
    assert classify_error(converted) is ErrorClass.RATE_LIMIT
    assert classify_error(timed) is ErrorClass.TRANSIENT
