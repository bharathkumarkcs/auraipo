"""Text-line gap filler and the net-worth fallback (SYNTHETIC pages and candidates)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.reading.pipeline import FOUND, ExtractedCandidate
from app.reading.text_fill import (
    NET_WORTH_DEFINITIONS_DIFFER,
    NET_WORTH_FROM_EQUITY,
    TEXT_LINE_ONLY,
    fill_from_text_lines,
    net_worth_fallback,
)

pytestmark = pytest.mark.unit

STANDALONE_PL = "\n".join(
    [
        "SYNTHETIC LIMITED",
        "RESTATED STANDALONE STATEMENT OF PROFIT & LOSS",
        "Particulars Note For the year ended",
        "31/03/2025",
        "For the year ended",
        "31/03/2024",
        "For the year ended 31/03/2023",
        "I Revenue from operations 20 1,358.38 1,866.78 1,059.28",
        "II Other income 21 10.00 12.00 9.00",
        "Profit for the year 96.78 55.25 13.91",
    ]
)
PROSE = "Our revenue from operations was 1,358.38 in Fiscal 2025 and 1,866.78 in Fiscal 2024."


def _cand(key, period, value, page=0, scope=None, flags=()):
    return ExtractedCandidate(
        field_key=key, kind="financial", status=FOUND, value_decimal=Decimal(value),
        value_text=None,
        period_key=f"x:{period}", period_end=period, scope=scope, unit_scale=None, page_index0=page,
        box=None, excerpt="rule", confidence=Decimal("0"), flags=tuple(flags),
    )  # fmt: skip


def test_statement_page_fills_missing_headline_values_with_a_flag():
    out = fill_from_text_lines([], [PROSE, STANDALONE_PL])
    got = {(c.field_key, c.period_end): c for c in out}
    rev = got[("fin.revenue_from_operations", date(2025, 3, 31))]
    assert rev.value_decimal == Decimal("1358.38") and rev.page_index0 == 1
    assert TEXT_LINE_ONLY in rev.flags
    assert got[("fin.pat", date(2023, 3, 31))].value_decimal == Decimal("13.91")


def test_prose_page_without_statement_title_is_never_used():
    assert fill_from_text_lines([], [PROSE]) == []


def test_existing_rule_values_are_not_duplicated():
    have = [_cand("fin.revenue_from_operations", date(2025, 3, 31), "1358.38", page=7)]
    out = fill_from_text_lines(have, [PROSE, STANDALONE_PL])
    revs = [c for c in out if c.field_key == "fin.revenue_from_operations"]
    assert {c.period_end for c in revs} == {date(2024, 3, 31), date(2023, 3, 31)}


def test_cfo_alias_counts_as_present():
    have = [_cand("cf.net_cash_operating", date(2025, 3, 31), "5.00")]
    page = (
        "Restated Statement of Cash Flows\nParticulars March 31, 2025\n"
        "Net cash generated from operating activities 5.00"
    )
    assert fill_from_text_lines(have, [page]) == []


def test_net_worth_falls_back_to_total_equity_with_a_flag():
    cands = [
        _cand("bs.total_equity", date(2025, 3, 31), "900.00", page=3, scope="consolidated"),
        _cand("bs.total_equity", date(2025, 3, 31), "880.00", page=9, scope="standalone"),
        _cand("bs.total_equity", date(2024, 3, 31), "700.00", page=3, scope="consolidated"),
        _cand("fin.net_worth", date(2024, 3, 31), "690.00", page=40),
    ]
    added = net_worth_fallback(cands)
    by_date = {c.period_end: c for c in added}
    nw = by_date[date(2025, 3, 31)]
    assert nw.field_key == "fin.net_worth" and nw.value_decimal == Decimal("900.00")
    assert nw.page_index0 == 3 and NET_WORTH_FROM_EQUITY in nw.flags
    assert NET_WORTH_DEFINITIONS_DIFFER not in nw.flags


def test_equity_is_shown_beside_a_printed_net_worth_that_differs():
    cands = [
        _cand("bs.total_equity", date(2024, 3, 31), "700.00", page=3, scope="consolidated"),
        _cand("fin.net_worth", date(2024, 3, 31), "690.00", page=40),
    ]
    added = net_worth_fallback(cands)
    assert len(added) == 1
    second = added[0]
    assert second.value_decimal == Decimal("700.00")
    assert {NET_WORTH_FROM_EQUITY, NET_WORTH_DEFINITIONS_DIFFER} <= set(second.flags)


def test_no_second_candidate_when_equity_equals_the_printed_net_worth():
    cands = [
        _cand("bs.total_equity", date(2024, 3, 31), "690.00", page=3, scope="consolidated"),
        _cand("fin.net_worth", date(2024, 3, 31), "690.00", page=40),
    ]
    assert net_worth_fallback(cands) == []
