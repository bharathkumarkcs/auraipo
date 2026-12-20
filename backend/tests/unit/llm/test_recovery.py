"""T-AIR-37..44: probes, recovery and return to the top of the chain (AC-AI-5)."""

from __future__ import annotations

import pytest
from app.llm.contracts import ProviderError, ProviderState
from app.llm.health import FailoverSettings
from tests.unit.llm.fakes import make_request, three_tier

QUOTA = ProviderError("You exceeded your current quota, check billing", status_code=429)
BAD_KEY = ProviderError("invalid x-api-key", status_code=401)
SETTINGS = FailoverSettings(probe_interval_s=30, quota_cooldown_s=60)


@pytest.mark.unit
def test_quota_out_provider_is_probed_after_cooldown_and_returns_to_up() -> None:
    """T-AIR-37"""
    h = three_tier(failover=SETTINGS)
    h.providers["primary"].script = [QUOTA]
    h.router.call(make_request(user="first"))
    assert h.router.health["primary"].state is ProviderState.QUOTA_OUT

    h.clock.advance(61)
    h.router.call(make_request(user="after recovery"))

    assert h.router.health["primary"].state is ProviderState.UP  # type: ignore[comparison-overlap]
    assert any(r.prompt_key == "probe" for r in h.providers["primary"].requests)


@pytest.mark.unit
def test_no_probe_inside_the_cooldown() -> None:
    """T-AIR-38"""
    h = three_tier(failover=SETTINGS)
    h.providers["primary"].script = [QUOTA]
    h.router.call(make_request(user="first"))

    h.clock.advance(20)
    h.router.call(make_request(user="second"))

    assert not any(r.prompt_key == "probe" for r in h.providers["primary"].requests)


@pytest.mark.unit
def test_failed_probe_keeps_provider_out_and_waits_for_next_interval() -> None:
    """T-AIR-39"""
    h = three_tier(failover=SETTINGS)
    h.providers["primary"].default = QUOTA
    h.router.call(make_request(user="first"))

    h.clock.advance(61)
    h.router.call(make_request(user="probe fails"))
    probes_after_first = [r for r in h.providers["primary"].requests if r.prompt_key == "probe"]
    h.clock.advance(5)
    h.router.call(make_request(user="too soon"))
    probes_after_second = [r for r in h.providers["primary"].requests if r.prompt_key == "probe"]

    assert h.router.health["primary"].state is ProviderState.QUOTA_OUT
    assert len(probes_after_first) == 1
    assert len(probes_after_second) == 1


@pytest.mark.unit
def test_after_recovery_next_call_goes_to_top_of_chain() -> None:
    """T-AIR-40 AC-AI-5"""
    h = three_tier(failover=SETTINGS)
    h.providers["primary"].script = [QUOTA]
    assert h.router.call(make_request(user="a")).provider == "second"

    h.clock.advance(61)
    result = h.router.call(make_request(user="b"))

    assert result.provider == "primary"
    assert result.banner == ""


@pytest.mark.unit
def test_in_flight_call_is_not_restarted_when_primary_recovers_midway() -> None:
    """T-AIR-41 AC-AI-5: recovery during a call does not restart that call."""
    h = three_tier(failover=SETTINGS)
    h.providers["primary"].script = [QUOTA]
    h.router.call(make_request(user="a"))
    h.clock.advance(61)

    second = h.providers["second"]
    # The primary is healthy again by the time the second provider is asked.
    second.on_call = lambda: h.router.health["primary"].record_success()
    h.router.health["primary"].state = ProviderState.QUOTA_OUT  # still out when the call starts
    h.router.health["primary"].blocked_until = h.clock.now + 1000  # so the start probe is skipped
    result = h.router.call(make_request(user="in flight"))

    assert result.provider == "second"
    assert len([r for r in second.real_calls if r.user == "in flight"]) == 1


@pytest.mark.unit
def test_bad_key_provider_is_not_probed_until_admin_resets_it() -> None:
    """T-AIR-42"""
    h = three_tier(failover=SETTINGS)
    h.providers["primary"].script = [BAD_KEY]
    h.router.call(make_request(user="a"))

    h.clock.advance(10_000)
    h.router.call(make_request(user="b"))

    assert h.router.health["primary"].state is ProviderState.DOWN
    assert not any(r.prompt_key == "probe" for r in h.providers["primary"].requests)
    h.router.health["primary"].admin_reset()
    assert h.router.call(make_request(user="c")).provider == "primary"


@pytest.mark.unit
def test_breaker_open_provider_recovers_through_probe() -> None:
    """T-AIR-43"""
    server = ProviderError("boom", status_code=500)
    h = three_tier(
        failover=FailoverSettings(
            max_retries=0, breaker_fails=2, breaker_cooldown_s=30, probe_interval_s=10
        )
    )
    h.providers["primary"].script = [server, server]
    h.router.call(make_request(user="a"))
    h.router.call(make_request(user="b"))
    assert h.router.health["primary"].state is ProviderState.OPEN

    h.clock.advance(31)
    h.router.call(make_request(user="c"))

    assert h.router.health["primary"].state is ProviderState.UP  # type: ignore[comparison-overlap]


@pytest.mark.unit
def test_recovery_event_is_recorded() -> None:
    """T-AIR-44"""
    h = three_tier(failover=SETTINGS)
    h.providers["primary"].script = [QUOTA]
    h.router.call(make_request(user="a"))
    h.clock.advance(61)
    h.router.call(make_request(user="b"))

    states = [(e.from_state, e.to_state) for e in h.sink.failovers if e.provider == "primary"]

    assert (ProviderState.QUOTA_OUT, ProviderState.UP) in states
