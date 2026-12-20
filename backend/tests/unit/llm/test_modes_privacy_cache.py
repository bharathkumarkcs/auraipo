"""T-AIR-45..60: modes, privacy gate (AC-AI-3), verified cache (AC-AI-4), replay, kill switch."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from app.llm.cache import InMemoryReplayStore, request_hash
from app.llm.contracts import DataLabel, Mode, ProviderError, ResultMode
from app.llm.privacy import highest_label
from app.llm.router import ModeLockedError
from tests.unit.llm.fakes import OK_JSON, make_request, three_tier

BAD_KEY = ProviderError("invalid x-api-key", status_code=401)


def _ok(text: str) -> str | None:
    return None if text == OK_JSON else "bad"


@pytest.mark.unit
def test_mode_off_is_deterministic_and_calls_nothing() -> None:
    """T-AIR-45"""
    h = three_tier(mode=Mode.OFF)

    result = h.router.call(make_request())

    assert result.is_deterministic and result.reason == "MODE_OFF"
    assert all(not p.requests for p in h.providers.values())


@pytest.mark.unit
@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        pytest.param(Mode.CLOUD, "primary", id="T-AIR-46-cloud"),
        pytest.param(Mode.LOCAL, "local", id="T-AIR-47-local"),
        pytest.param(Mode.HYBRID, "local", id="T-AIR-48-hybrid-local-first"),
        pytest.param(Mode.AUTO, "primary", id="T-AIR-49-auto-cloud-first"),
    ],
)
def test_mode_picks_the_first_provider_of_its_chain(mode: Mode, expected: str) -> None:
    h = three_tier(mode=mode)

    assert h.router.call(make_request()).provider == expected


@pytest.mark.unit
def test_hybrid_falls_back_to_cloud_when_local_fails() -> None:
    """T-AIR-50"""
    h = three_tier(mode=Mode.HYBRID)
    h.providers["local"].default = ProviderError(
        "Connection refused", error_type="APIConnectionError"
    )

    result = h.router.call(make_request())

    assert result.provider == "primary"


@pytest.mark.unit
def test_confidential_input_never_reaches_an_unapproved_cloud_provider() -> None:
    """T-AIR-51 AC-AI-3 (transport spy)."""
    h = three_tier()

    result = h.router.call(make_request(label=DataLabel.CONFIDENTIAL))

    assert result.provider == "local"
    for name in ("primary", "second"):
        assert not h.providers[name].requests
    assert "primary:PRIVACY_CONFIDENTIAL" in result.attempts


@pytest.mark.unit
def test_confidential_with_local_down_returns_deterministic_not_cloud() -> None:
    """T-AIR-52 AC-AI-3: the safe failure is to stop, never to leak."""
    h = three_tier()
    h.providers["local"].default = BAD_KEY

    result = h.router.call(make_request(label=DataLabel.CONFIDENTIAL))

    assert result.is_deterministic
    assert not h.providers["primary"].requests and not h.providers["second"].requests


@pytest.mark.unit
def test_internal_input_goes_only_to_endpoints_approved_for_internal() -> None:
    """T-AIR-53"""
    from app.llm.providers import cloud_config
    from tests.unit.llm.fakes import FakeProvider, Harness

    public_only = FakeProvider(cloud_config("pub", "m1"))
    enterprise = FakeProvider(
        cloud_config(
            "ent",
            "m2",
            approved_labels=frozenset({DataLabel.PUBLIC, DataLabel.INTERNAL}),
        )
    )
    h = Harness([public_only, enterprise])

    result = h.router.call(make_request(label=DataLabel.INTERNAL))

    assert result.provider == "ent"
    assert not public_only.requests


@pytest.mark.unit
def test_prompt_label_is_the_highest_label_of_its_parts() -> None:
    """T-AIR-54"""
    assert highest_label([DataLabel.PUBLIC, DataLabel.CONFIDENTIAL, DataLabel.INTERNAL]) is (
        DataLabel.CONFIDENTIAL
    )
    assert highest_label([]) is DataLabel.PUBLIC


@pytest.mark.unit
def test_verified_answer_is_cached_and_served_when_cloud_is_unavailable() -> None:
    """T-AIR-55 AC-AI-4"""
    h = three_tier()
    first = h.router.call(make_request(), validate=_ok)
    for p in h.providers.values():
        p.default = BAD_KEY
    before = sum(len(p.requests) for p in h.providers.values())

    again = h.router.call(make_request(), validate=_ok)

    assert first.text == again.text == OK_JSON
    assert again.mode is ResultMode.CACHE
    assert sum(len(p.requests) for p in h.providers.values()) == before


@pytest.mark.unit
def test_unvalidated_or_invalid_answers_are_not_cached() -> None:
    """T-AIR-56"""
    h = three_tier()
    h.router.call(make_request(user="no validator"))
    h.providers["primary"].default = "bad"
    h.router.call(make_request(user="invalid"), validate=_ok)
    h.providers["primary"].default = OK_JSON

    first = h.router.call(make_request(user="no validator"))

    assert first.mode is ResultMode.MODEL


@pytest.mark.unit
def test_cache_expires_after_seven_days_and_skips_non_zero_temperature() -> None:
    """T-AIR-57"""
    h = three_tier()
    h.router.call(make_request(), validate=_ok)
    h.clock.advance(7 * 24 * 3600 + 1)

    assert h.router.call(make_request(), validate=_ok).mode is ResultMode.MODEL
    h.router.call(make_request(temperature=0.7), validate=_ok)
    assert h.router.call(make_request(temperature=0.7), validate=_ok).mode is ResultMode.MODEL


@pytest.mark.unit
def test_cache_key_changes_with_prompt_version() -> None:
    """T-AIR-58"""
    assert request_hash(make_request(prompt_version="1")) != request_hash(
        make_request(prompt_version="2")
    )
    assert request_hash(make_request(deal_id="a")) == request_hash(make_request(deal_id="b"))


@pytest.mark.unit
def test_replay_serves_recorded_responses_and_misses_are_deterministic() -> None:
    """T-AIR-59"""
    request = make_request()
    store = InMemoryReplayStore({request_hash(request): OK_JSON})
    h = three_tier(mode=Mode.REPLAY, replay=store)

    hit = h.router.call(request)
    miss = h.router.call(make_request(user="never recorded"))

    assert hit.mode is ResultMode.REPLAY and hit.text == OK_JSON
    assert miss.is_deterministic and miss.reason == "REPLAY_MISS"
    assert all(not p.requests for p in h.providers.values())


@pytest.mark.unit
def test_kill_switch_takes_effect_on_next_call_is_audited_and_overrides_lock() -> None:
    """T-AIR-60"""
    h = three_tier(locked=True)
    assert h.router.call(make_request(user="before")).provider == "primary"

    h.router.engage_kill_switch("admin-1")
    after = h.router.call(make_request(user="after"))

    assert after.is_deterministic and after.reason == "MODE_OFF"
    assert ("ai.kill_switch_on", {"actor": "admin-1"}) in h.sink.audits
    with pytest.raises(ModeLockedError):
        h.router.set_mode(Mode.CLOUD, "admin-1")
    h.router.release_kill_switch("admin-1")
    assert h.router.call(make_request(user="released")).provider == "primary"


@pytest.mark.unit
def test_mode_change_is_audited_when_not_locked() -> None:
    """T-AIR-61"""
    h = three_tier()

    h.router.set_mode(Mode.LOCAL, "admin-2")

    assert h.router.mode is Mode.LOCAL
    assert ("ai.mode_changed", {"mode": "local", "actor": "admin-2"}) in h.sink.audits


@pytest.mark.unit
def test_call_log_has_tokens_cost_latency_and_no_document_text() -> None:
    """T-AIR-62"""
    h = three_tier()
    h.router.call(make_request(user="SECRET DOCUMENT TEXT"))

    record = h.sink.calls[-1]

    assert record.input_tokens == 10 and record.provider == "primary"
    assert "SECRET" not in record.model_dump_json()


@pytest.mark.unit
def test_llm_and_trust_packages_import_no_database_or_api_code() -> None:
    """T-AIR-63 AC-AI-6 (structural): the AI core has no path to write accepted values."""
    forbidden = (
        "sqlalchemy",
        "app.models",
        "app.api",
        "app.db",
        "app.review",
        "alembic",
    )
    root = Path(__file__).resolve().parents[3] / "app"
    offenders: list[str] = []
    for package in ("llm", "trust"):
        for path in (root / package).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = []
                if isinstance(node, ast.Import):
                    names = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    names = [node.module]
                offenders += [f"{path.name}:{n}" for n in names if n.startswith(forbidden)]
    assert offenders == []
