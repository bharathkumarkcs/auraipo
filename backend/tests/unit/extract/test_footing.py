"""Footing identities on extracted candidates (SYNTHETIC values; no document value is used).

Balance sheet: total assets = total equity and liabilities, and = total equity + total liabilities.
P&L: revenue from operations + other income = total income.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.extract.candidate_store import conflict_items_from_footing
from app.extract.financials import Candidate, Statement
from app.extract.footing import FootingResult, FootingStatus, check_footings
from app.reading.types import PeriodKind

END = date(2026, 3, 31)


def cand(key: str, value: str | None, statement: Statement, page: int = 7) -> Candidate:
    return Candidate(
        key=key, label=key, value=None if value is None else Decimal(value),
        is_nil=value is None, period_end=END, period_kind=PeriodKind.POINT, page_index=page,
        row_top=Decimal(0), unit_scale=1, scope=None, statement=statement, raw=value or "-",
    )  # fmt: skip


def by_name(results: list[FootingResult], name: str) -> list[FootingResult]:
    return [r for r in results if r.identity == name]


@pytest.mark.unit
def test_balance_sheet_foots() -> None:
    results = check_footings(
        [
            cand("bs.total_assets", "1,000.50".replace(",", ""), Statement.BS),
            cand("bs.total_equity_and_liabilities", "1000.50", Statement.BS),
            cand("bs.total_equity", "400.25", Statement.BS),
            cand("bs.total_liabilities", "600.25", Statement.BS),
        ]
    )

    assert [r.status for r in by_name(results, "assets = equity and liabilities")] == [
        FootingStatus.PASS
    ]
    assert [r.status for r in by_name(results, "assets = equity + liabilities")] == [
        FootingStatus.PASS
    ]


@pytest.mark.unit
def test_balance_sheet_that_does_not_foot_fails_with_the_difference() -> None:
    results = check_footings(
        [
            cand("bs.total_assets", "1000.50", Statement.BS),
            cand("bs.total_equity_and_liabilities", "1000.40", Statement.BS),
        ]
    )

    (result,) = by_name(results, "assets = equity and liabilities")
    assert result.status is FootingStatus.FAIL
    assert result.difference == Decimal("0.10")


@pytest.mark.unit
def test_income_foots_and_a_missing_term_is_not_checked() -> None:
    results = check_footings(
        [
            cand("fin.revenue_from_operations", "360.08", Statement.PNL),
            cand("fin.other_income", "13.16", Statement.PNL),
            cand("fin.total_income", "373.24", Statement.PNL),
            cand("fin.revenue_from_operations", "10.00", Statement.PNL, page=8),
            cand("fin.total_income", "12.00", Statement.PNL, page=8),
        ]
    )

    statuses = {
        (r.page_index, r.status) for r in by_name(results, "revenue + other income = total income")
    }
    assert statuses == {(7, FootingStatus.PASS), (8, FootingStatus.NOT_CHECKED)}


@pytest.mark.unit
def test_nil_term_counts_as_not_checked_never_as_zero() -> None:
    results = check_footings(
        [
            cand("fin.revenue_from_operations", "10.00", Statement.PNL),
            cand("fin.other_income", None, Statement.PNL),
            cand("fin.total_income", "10.00", Statement.PNL),
        ]
    )

    (result,) = by_name(results, "revenue + other income = total income")
    assert result.status is FootingStatus.NOT_CHECKED


@pytest.mark.unit
def test_liability_lines_sum_foots_and_wrong_line_creates_conflict_item() -> None:
    ok = check_footings(
        [
            cand("bs.total_assets", "1000.0", Statement.BS),
            cand("bs.total_equity", "250.0", Statement.BS),
            cand("fin.total_financial_liabilities", "700.0", Statement.BS),
            cand("fin.total_non_financial_liabilities", "50.0", Statement.BS),
        ]
    )
    (res_ok,) = by_name(ok, "sum(liability lines) = total assets - total equity")
    assert res_ok.status is FootingStatus.PASS
    assert res_ok.inputs == {
        "fin.total_financial_liabilities": Decimal("700.0"),
        "fin.total_non_financial_liabilities": Decimal("50.0"),
        "bs.total_assets": Decimal("1000.0"),
        "bs.total_equity": Decimal("250.0"),
    }
    assert by_name(ok, "assets = equity + liabilities") == []

    bad = check_footings(
        [
            cand("bs.total_assets", "1000.0", Statement.BS),
            cand("bs.total_equity", "250.0", Statement.BS),
            cand("bs.total_non_current_liabilities", "500.0", Statement.BS),
            cand("bs.total_current_liabilities", "200.0", Statement.BS),  # off by 50.0
        ]
    )
    (res_bad,) = by_name(bad, "sum(liability lines) = total assets - total equity")
    assert res_bad.status is FootingStatus.FAIL
    assert res_bad.difference == Decimal("50.0")
    conflicts = conflict_items_from_footing(bad)
    assert len(conflicts) == 1
    assert conflicts[0].kind == "FOOTING"
    assert conflicts[0].field_key == "sum(liability lines) = total assets - total equity"


@pytest.mark.unit
def test_incomplete_liability_sum_is_not_checked_with_reason() -> None:
    incomplete = check_footings(
        [
            cand("bs.total_assets", "1000.0", Statement.BS),
            cand("bs.total_equity", "250.0", Statement.BS),
            cand("fin.total_financial_liabilities", "700.0", Statement.BS),
        ]
    )
    (res,) = by_name(incomplete, "sum(liability lines) = total assets - total equity")
    assert res.status is FootingStatus.NOT_CHECKED
    assert res.reason != ""


@pytest.mark.unit
def test_tax_components_foot_pbt_to_pat_when_tax_total_not_printed() -> None:
    res = check_footings(
        [
            cand("fin.pbt", "500.00", Statement.PNL),
            cand("fin.current_tax", "100.00", Statement.PNL),
            cand("fin.mat_credit", None, Statement.PNL),
            cand("fin.deferred_tax", "25.00", Statement.PNL),
            cand("fin.pat", "375.00", Statement.PNL),
        ]
    )
    (tax_res,) = by_name(res, "PBT - sum(tax lines) = PAT")
    assert tax_res.status is FootingStatus.PASS
    assert by_name(res, "PBT - tax = PAT") == []


def test_failing_terms_name_the_candidates_a_failed_check_involves() -> None:
    from app.extract.footing import failing_terms

    items = [
        cand("bs.total_assets", "100", Statement.BS),
        cand("bs.total_equity_and_liabilities", "90", Statement.BS),
        cand("fin.revenue_from_operations", "5", Statement.PNL),
    ]
    results = check_footings(items)
    terms = failing_terms(results)
    assert ("bs.total_assets", END, None) in terms
    assert ("bs.total_equity_and_liabilities", END, None) in terms
    assert ("fin.revenue_from_operations", END, None) not in terms


def test_a_passing_check_names_no_terms() -> None:
    from app.extract.footing import failing_terms

    items = [
        cand("bs.total_assets", "100", Statement.BS),
        cand("bs.total_equity_and_liabilities", "100", Statement.BS),
    ]
    assert failing_terms(check_footings(items)) == frozenset()
