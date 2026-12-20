"""The reviewer active-time tool: gaps are capped at 10 minutes (SYNTHETIC timestamps)."""

from __future__ import annotations

import importlib.util
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit
ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location("active_time", ROOT / "tools" / "active_time.py")
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules["active_time"] = mod
spec.loader.exec_module(mod)
T0 = datetime(2000, 1, 1, tzinfo=UTC)


def at(minutes: float) -> datetime:
    return T0 + timedelta(minutes=minutes)


def test_short_gaps_are_summed_exactly() -> None:
    assert mod.active_seconds([at(0), at(2), at(5)]) == 300


def test_a_long_pause_counts_as_ten_minutes() -> None:
    assert mod.active_seconds([at(0), at(1), at(61)]) == 60 + 600


def test_a_gap_of_exactly_ten_minutes_counts_in_full() -> None:
    assert mod.active_seconds([at(0), at(10)]) == 600


def test_zero_or_one_event_is_zero_and_order_does_not_matter() -> None:
    assert mod.active_seconds([]) == 0
    assert mod.active_seconds([at(3)]) == 0
    assert mod.active_seconds([at(5), at(0)]) == 300


def test_only_events_of_the_chosen_actor_kind_count() -> None:
    events = [
        {"actor_kind": "USER", "created_at": "2000-01-01T00:00:00Z"},
        {"actor_kind": "SYSTEM", "created_at": "2000-01-01T00:03:00Z"},
        {"actor_kind": "USER", "created_at": "2000-01-01T00:05:00+00:00"},
    ]
    assert mod.active_seconds(mod.times_from_events(events)) == 300
    assert mod.active_seconds(mod.times_from_events(events, "SYSTEM")) == 0
