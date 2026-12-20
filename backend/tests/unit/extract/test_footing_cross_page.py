"""T1: footing groups per statement, period and basis across pages (SYNTHETIC values)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.extract.financials import Candidate, Statement
from app.extract.footing import FootingResult, FootingStatus, check_footings
from app.reading.types import PeriodKind

END = date(2026, 3, 31)
PRIOR = date(2025, 3, 31)
NAME_BS = "assets = equity + liabilities"
NAME_PAT = "PBT - tax = PAT"


def cand(
    key: str,
    value: str | None,
    statement: Statement,
    page: int,
    period: date = END,
    scope: str | None = "CONSOLIDATED",
) -> Candidate:
    return Candidate(
        key=key, label=key, value=None if value is None else Decimal(value),
        is_nil=value is None, period_end=period, period_kind=PeriodKind.POINT, page_index=page,
        row_top=Decimal(0), unit_scale=1, scope=scope, statement=statement, raw=value or "-",
    )  # fmt: skip


def of(results: list[FootingResult], name: str) -> list[FootingResult]:
    return [r for r in results if r.identity == name]


@pytest.mark.unit
def test_balance_sheet_totals_printed_on_different_pages_are_checked() -> None:
    results = check_footings(
        [
            cand("bs.total_assets", "1000.50", Statement.BS, 91),
            cand("bs.total_equity", "400.25", Statement.BS, 92),
            cand("bs.total_liabilities", "600.25", Statement.BS, 93),
        ]
    )
    (result,) = of(results, NAME_BS)
    assert result.status is FootingStatus.PASS
    assert result.pages == (91, 92, 93)


@pytest.mark.unit
def test_cross_page_difference_is_a_fail_with_the_difference() -> None:
    results = check_footings(
        [
            cand("bs.total_assets", "1000.50", Statement.BS, 91),
            cand("bs.total_equity", "400.25", Statement.BS, 92),
            cand("bs.total_liabilities", "600.00", Statement.BS, 93),
        ]
    )
    (result,) = of(results, NAME_BS)
    assert (result.status, result.difference) == (FootingStatus.FAIL, Decimal("0.25"))


@pytest.mark.unit
def test_periods_and_bases_are_never_mixed() -> None:
    results = check_footings(
        [
            cand("bs.total_assets", "1000.50", Statement.BS, 91),
            cand("bs.total_equity", "400.25", Statement.BS, 92, period=PRIOR),
            cand("bs.total_liabilities", "600.25", Statement.BS, 93, scope="STANDALONE"),
        ]
    )
    assert {r.status for r in of(results, NAME_BS)} == {FootingStatus.NOT_CHECKED}
    assert len(of(results, NAME_BS)) == 3


@pytest.mark.unit
def test_same_value_repeated_on_two_pages_is_not_ambiguous() -> None:
    results = check_footings(
        [
            cand("bs.total_assets", "1000.50", Statement.BS, 10),
            cand("bs.total_assets", "1000.50", Statement.BS, 91),
            cand("bs.total_equity", "400.25", Statement.BS, 92),
            cand("bs.total_liabilities", "600.25", Statement.BS, 93),
        ]
    )
    (result,) = of(results, NAME_BS)
    assert result.status is FootingStatus.PASS


@pytest.mark.unit
def test_two_different_values_for_one_term_are_not_checked() -> None:
    results = check_footings(
        [
            cand("bs.total_assets", "1000.50", Statement.BS, 10),
            cand("bs.total_assets", "999.00", Statement.BS, 91),
            cand("bs.total_equity", "400.25", Statement.BS, 92),
            cand("bs.total_liabilities", "600.25", Statement.BS, 93),
        ]
    )
    assert {r.status for r in of(results, NAME_BS)} == {FootingStatus.NOT_CHECKED}


@pytest.mark.unit
def test_pbt_less_tax_equals_pat() -> None:
    ok = check_footings(
        [
            cand("fin.pbt", "50.00", Statement.PNL, 94),
            cand("fin.tax_expense", "12.50", Statement.PNL, 94),
            cand("fin.pat", "37.50", Statement.PNL, 94),
        ]
    )
    bad = check_footings(
        [
            cand("fin.pbt", "50.00", Statement.PNL, 94),
            cand("fin.tax_expense", "12.50", Statement.PNL, 94),
            cand("fin.pat", "37.00", Statement.PNL, 94),
        ]
    )
    assert [r.status for r in of(ok, NAME_PAT)] == [FootingStatus.PASS]
    assert [r.status for r in of(bad, NAME_PAT)] == [FootingStatus.FAIL]
