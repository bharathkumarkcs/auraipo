"""P7.2 as-of replay excludes future evidence and versions."""

from datetime import UTC, datetime, timedelta

from app.workflow.replay import ReplayRecord, replay_as_of

T0 = datetime(2026, 10, 14, 12, tzinfo=UTC)


def test_replay_selects_latest_available_by_kind_and_key() -> None:
    records = (
        ReplayRecord("evidence", "pat", "v1", T0, {"value": "50.88"}),
        ReplayRecord("evidence", "pat", "v2", T0 + timedelta(days=1), {"value": "52.9"}),
        ReplayRecord("snapshot", "price", "s1", T0, {"value": "700"}),
        ReplayRecord("rule", "pack", "r1", T0, {"version": "SYNTHETIC-1"}),
        ReplayRecord("engine", "calc", "e1", T0, {"version": "0.1"}),
        ReplayRecord("model", "reader", "m1", T0, {"version": "off"}),
        ReplayRecord("prompt", "reader", "p1", T0, {"version": "off"}),
    )
    old = replay_as_of(records, T0)
    assert old[("evidence", "pat")].payload["value"] == "50.88"
    assert len(old) == 6
    new = replay_as_of(records, T0 + timedelta(days=2))
    assert new[("evidence", "pat")].payload["value"] == "52.9"
