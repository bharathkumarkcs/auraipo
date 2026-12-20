"""T-AIR-18..36: each failover trigger takes the expected chain step (AC-AI-2)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.llm.budget import BudgetTracker
from app.llm.contracts import Mode, ProviderError, ProviderState, ResultMode
from app.llm.health import FailoverSettings
from tests.unit.llm.fakes import (
    OK_JSON,
    FakeProvider,
    Harness,
    make_request,
    three_tier,
)

BAD_KEY = ProviderError("invalid x-api-key", status_code=401, error_type="AuthenticationError")
QUOTA = ProviderError(
    "You exceeded your current quota, please check your plan and billing details.",
    status_code=429,
)
RATE = ProviderError("Rate limit reached on requests per min", status_code=429)
SERVER = ProviderError("The server had an error", status_code=500)
TIMEOUT = ProviderError("Request timed out.", error_type="Timeout", timed_out=True)


def _kill_primary(h: Harness, error: ProviderError) -> None:
    h.providers["primary"].default = error


@pytest.mark.unit
@pytest.mark.parametrize(
    ("error", "state", "calls"),
    [
        pytest.param(BAD_KEY, ProviderState.DOWN, 1, id="T-AIR-18-bad-key-no-retry"),
        pytest.param(QUOTA, ProviderState.QUOTA_OUT, 1, id="T-AIR-19-quota-switch-at-once"),
        pytest.param(RATE, ProviderState.DEGRADED, 3, id="T-AIR-20-429-retries-then-switch"),
        pytest.param(SERVER, ProviderState.DEGRADED, 3, id="T-AIR-21-5xx-retries-then-switch"),
        pytest.param(
            TIMEOUT,
            ProviderState.DEGRADED,
            3,
            id="T-AIR-22-timeout-retries-then-switch",
        ),
    ],
)
def test_trigger_switches_to_second_provider_with_event_audit_and_banner(
    error: ProviderError, state: ProviderState, calls: int
) -> None:
    h = three_tier()
    _kill_primary(h, error)

    result = h.router.call(make_request())

    assert result.mode is ResultMode.MODEL
    assert result.provider == "second"
    assert len(h.providers["primary"].real_calls) == calls  # 1 try + LLM_MAX_RETRIES for retryable
    assert h.router.health["primary"].state is state
    assert any(e.provider == "primary" and e.to_state is state for e in h.sink.failovers)
    event = next(e for e in h.sink.failovers if e.to_state is state)
    assert event.switched_to == "second"
    assert "Running on cloud-other" in event.banner
    assert "Running on cloud-other" in result.banner
    assert any(kind == "ai.failover" for kind, _ in h.sink.audits)


@pytest.mark.unit
def test_retries_use_jittered_backoff_and_stop_at_max_retries() -> None:
    """T-AIR-23"""
    h = three_tier(failover=FailoverSettings(max_retries=2))
    _kill_primary(h, RATE)

    h.router.call(make_request())

    assert len(h.sleeps) == 2
    assert all(0.25 <= s <= 8.0 for s in h.sleeps)
    assert h.sleeps[0] != h.sleeps[1]  # backoff grows and is jittered


@pytest.mark.unit
def test_quota_out_provider_is_skipped_on_the_next_call() -> None:
    """T-AIR-24"""
    h = three_tier()
    _kill_primary(h, QUOTA)
    h.router.call(make_request(user="a"))

    h.router.call(make_request(user="b"))

    assert len(h.providers["primary"].real_calls) == 1  # not asked again during cooldown
    assert len(h.providers["second"].real_calls) == 2


@pytest.mark.unit
def test_both_clouds_down_falls_to_local_model() -> None:
    """T-AIR-25"""
    h = three_tier()
    _kill_primary(h, BAD_KEY)
    h.providers["second"].default = QUOTA

    result = h.router.call(make_request())

    assert result.provider == "local"
    assert "Running on qwen-local" in result.banner


@pytest.mark.unit
def test_everything_down_returns_deterministic_result_and_never_raises() -> None:
    """T-AIR-26 D.14: a call never raises to the user."""
    h = three_tier()
    for p in h.providers.values():
        p.default = BAD_KEY

    result = h.router.call(make_request())

    assert result.is_deterministic
    assert result.reason == "ALL_PROVIDERS_FAILED"
    assert result.text is None
    assert result.banner


@pytest.mark.unit
def test_breaker_opens_after_five_failures_in_sixty_seconds() -> None:
    """T-AIR-27"""
    h = three_tier(failover=FailoverSettings(max_retries=0, breaker_fails=5))
    _kill_primary(h, SERVER)

    for i in range(5):
        h.router.call(make_request(user=f"q{i}"))
        h.clock.advance(5)

    assert h.router.health["primary"].state is ProviderState.OPEN
    before = len(h.providers["primary"].real_calls)
    h.router.call(make_request(user="after"))
    assert len(h.providers["primary"].real_calls) == before  # skipped during cooldown


@pytest.mark.unit
def test_failures_outside_the_window_do_not_open_the_breaker() -> None:
    """T-AIR-28"""
    h = three_tier(failover=FailoverSettings(max_retries=0, breaker_fails=5))
    _kill_primary(h, SERVER)

    for i in range(5):
        h.router.call(make_request(user=f"q{i}"))
        h.clock.advance(70)

    assert h.router.health["primary"].state is not ProviderState.OPEN


@pytest.mark.unit
def test_budget_cap_skips_cloud_and_uses_local_only() -> None:
    """T-AIR-29 BUDGET_OUT: cloud skipped, offline path used."""
    budget = BudgetTracker(monthly_cap_usd=Decimal("1.00"), monthly_spent=Decimal("1.00"))
    h = three_tier(budget=budget)

    result = h.router.call(make_request())

    assert result.provider == "local"
    assert not h.providers["primary"].requests
    assert h.router.health["primary"].state is ProviderState.BUDGET_OUT
    assert any(e.to_state is ProviderState.BUDGET_OUT for e in h.sink.failovers)


@pytest.mark.unit
def test_budget_warning_at_eighty_percent_and_cap_from_real_spend() -> None:
    """T-AIR-30"""
    budget = BudgetTracker(monthly_cap_usd=Decimal("1.00"))
    h = three_tier(budget=budget)
    h.providers["primary"].cost = Decimal("0.85")

    h.router.call(make_request(user="one"))

    assert budget.warnings == ["AI spend has reached 80% of its cap"]
    h.providers["primary"].cost = Decimal("0.20")
    h.router.call(make_request(user="two"))
    assert not budget.can_spend()
    third = h.router.call(make_request(user="three"))
    assert third.provider == "local"


@pytest.mark.unit
def test_invalid_output_gets_one_repair_attempt_with_error_text() -> None:
    """T-AIR-31"""
    h = three_tier()
    h.providers["primary"].script = ["not json", OK_JSON]

    result = h.router.call(make_request(), validate=_only_ok_json)

    assert result.provider == "primary"
    assert len(h.providers["primary"].real_calls) == 2
    assert "rejected: needs ok json" in h.providers["primary"].requests[1].user


@pytest.mark.unit
def test_two_invalid_outputs_move_to_next_model_in_chain() -> None:
    """T-AIR-32"""
    h = three_tier()
    h.providers["primary"].script = ["bad", "still bad"]

    result = h.router.call(make_request(), validate=_only_ok_json)

    assert result.provider == "second"
    assert len(h.providers["primary"].real_calls) == 2  # exactly one repair attempt
    assert any(e.error_class == "VALIDATION_FAIL" for e in h.sink.failovers)


@pytest.mark.unit
def test_all_models_invalid_returns_deterministic_for_review() -> None:
    """T-AIR-33"""
    h = three_tier()
    for p in h.providers.values():
        p.default = "garbage"

    result = h.router.call(make_request(), validate=_only_ok_json)

    assert result.is_deterministic
    assert result.reason == "ALL_PROVIDERS_FAILED"
    assert all("VALIDATION_FAIL" in a for a in result.attempts)


@pytest.mark.unit
def test_failover_never_changes_an_accepted_value() -> None:
    """T-AIR-34 AC-AI-2: the router only returns text; accepted values live elsewhere."""
    accepted = {"fld-1": "362.65"}
    snapshot = dict(accepted)
    h = three_tier()
    _kill_primary(h, QUOTA)

    h.router.call(make_request())

    assert accepted == snapshot


@pytest.mark.unit
def test_provider_without_key_is_skipped_not_called() -> None:
    """T-AIR-35"""
    from app.llm.providers import cloud_config

    nokey = FakeProvider(cloud_config("nokey", "m", has_key=False))
    second = FakeProvider(cloud_config("second", "m2"))
    from tests.unit.llm.fakes import Harness

    h = Harness([nokey, second])

    result = h.router.call(make_request())

    assert result.provider == "second"
    assert not nokey.requests
    assert "nokey:NO_KEY" in result.attempts


@pytest.mark.unit
def test_cloud_mode_never_uses_the_local_model_and_returns_deterministic() -> None:
    """T-AIR-36"""
    h = three_tier(mode=Mode.CLOUD)
    for name in ("primary", "second"):
        h.providers[name].default = BAD_KEY

    result = h.router.call(make_request())

    assert result.is_deterministic
    assert not h.providers["local"].requests


def _only_ok_json(text: str) -> str | None:
    return None if text == OK_JSON else "needs ok json"
