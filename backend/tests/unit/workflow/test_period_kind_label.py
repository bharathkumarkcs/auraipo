"""Period kind comes from the period label when the reading has no start and end dates."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace

import pytest
from app.workflow.deal_access import _period_kind


def _cand(start: date | None = None, end: date | None = None) -> SimpleNamespace:
    return SimpleNamespace(period_start=start, period_end=end)


@pytest.mark.parametrize(
    ("key", "kind"),
    [
        ("FULL_YEAR:2026-03-31", "FULL_YEAR"),
        ("POINT:2026-03-31", "POINT"),
        ("STUB:2025-06-30", "STUB"),
        ("STATIC", "STATIC"),
        ("FY25", "FULL_YEAR"),
        ("SOMETHING:2026-03-31", "UNKNOWN"),
        ("2026-03-31", "UNKNOWN"),
    ],
)
def test_kind_from_label(key: str, kind: str) -> None:
    assert _period_kind(key, _cand()) == kind  # type: ignore[arg-type]


def test_real_dates_win_over_label() -> None:
    from datetime import date

    quarter = _cand(date(2025, 4, 1), date(2025, 6, 30))
    assert _period_kind("FULL_YEAR:2025-06-30", quarter) == "STUB"  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("basis", "scope", "expected"),
    [
        ("RESTATED", "restated_consolidated", ("RESTATED", "CONSOLIDATED")),
        (None, "restated_standalone", ("RESTATED", "STANDALONE")),
        (None, "consolidated", ("RESTATED", "CONSOLIDATED")),
        ("audited", None, ("AUDITED", "CONSOLIDATED")),
    ],
)
def test_combined_scope_is_split(basis, scope, expected) -> None:  # type: ignore[no-untyped-def]
    from app.workflow.deal_access import basis_and_scope

    assert basis_and_scope(basis, scope) == expected
