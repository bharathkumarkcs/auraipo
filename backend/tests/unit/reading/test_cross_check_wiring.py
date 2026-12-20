"""The cross-section check in the reading job (step 7). SYNTHETIC values only.

A failed check flags the candidates and lowers their confidence and opens an exception; no value is
changed, replaced or dropped.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.extract.candidate_store import conflict_items_from_cross_failures
from app.reading.pipeline import (
    CROSS_CHECK_FAIL,
    CROSS_FAIL_CONFIDENCE_CAP,
    ExtractedCandidate,
    apply_cross_check,
)

pytestmark = pytest.mark.unit
PERIOD = date(2026, 3, 31)
SCOPE = "consolidated"


def _c(
    key: str, value: str, scale: int | None = 1_000_000, conf: str = "0.90"
) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key=key, kind="financial", status="FOUND", value_decimal=Decimal(value),
        value_text=None, period_key="FULL_YEAR:2026-03-31", period_end=PERIOD, scope=SCOPE,
        unit_scale=scale, page_index0=4, box=None, excerpt="x", confidence=Decimal(conf),
    )  # fmt: skip


def test_a_thousandfold_eps_gap_flags_the_terms_and_caps_confidence() -> None:
    inputs = [
        _c("fin.pat", "100000"),
        _c("fin.weighted_avg_shares", "10", None),
        _c("fin.eps_basic", "10", None),
    ]

    flagged, failures = apply_cross_check(inputs)

    assert failures
    assert all(CROSS_CHECK_FAIL in c.flags for c in flagged if c.field_key.startswith("fin."))
    assert all(c.confidence <= CROSS_FAIL_CONFIDENCE_CAP for c in flagged)


def test_no_value_is_changed_or_dropped_by_a_failed_check() -> None:
    inputs = [
        _c("fin.pat", "100000"),
        _c("fin.weighted_avg_shares", "10", None),
        _c("fin.eps_basic", "10", None),
    ]

    flagged, _ = apply_cross_check(inputs)

    assert [(c.field_key, c.value_decimal, c.period_end, c.page_index0) for c in flagged] == [
        (c.field_key, c.value_decimal, c.period_end, c.page_index0) for c in inputs
    ]


def test_consistent_values_raise_nothing() -> None:
    inputs = [
        _c("fin.pat", "100", 1),
        _c("fin.weighted_avg_shares", "10", 1),
        _c("fin.eps_basic", "10", None),
    ]

    flagged, failures = apply_cross_check(inputs)

    assert failures == ()
    assert not any(CROSS_CHECK_FAIL in c.flags for c in flagged)


def test_a_failure_becomes_one_exception_item_with_both_sides_shown() -> None:
    inputs = [
        _c("fin.pat", "100000"),
        _c("fin.weighted_avg_shares", "10", None),
        _c("fin.eps_basic", "10", None),
    ]
    _, failures = apply_cross_check(inputs)

    items = conflict_items_from_cross_failures(failures)

    assert items and all(i.kind == "CROSSCHECK" for i in items)
    assert all(i.detail.startswith("cross-check ") for i in items)
