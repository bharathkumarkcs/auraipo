"""Policy Tests and Limits and Headroom sheets from stored results. SYNTHETIC figures only."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.api.note_policy_sections import PolicyRow
from app.outputs.excel import build_workbook
from app.outputs.excel_policy import fill_policy_sheets
from openpyxl import Workbook

CRORE = Decimal(10_000_000)


def _rows() -> list[PolicyRow]:
    limit = {
        "limit_amount": str(150 * CRORE),
        "used": str(100 * CRORE),
        "headroom_before": str(50 * CRORE),
        "proposed": str(20 * CRORE),
        "headroom_after": str(30 * CRORE),
        "utilisation_pct_after": "80",
    }
    return [
        PolicyRow("BANK.RATING.001", "Policy p.40", "PASS", "OK", {}),
        PolicyRow("BANK.LIMIT.INTERNAL_IPO.001", "Policy p.41", "PASS", "OK", {"limit": limit}),
        PolicyRow(
            "BANK.PROFITABILITY.001",
            "Policy p.42",
            "MANUAL_REVIEW",
            "POLICY_CONFLICT",
            {"alternatives": [{"label": "reading A", "verdict": "PASS"}]},
        ),
    ]


def _book() -> Workbook:
    return build_workbook((), ()).workbook


@pytest.mark.unit
def test_policy_tests_sheet_lists_every_rule_with_clause_and_result() -> None:
    book = _book()
    fill_policy_sheets(book, _rows(), {})
    sheet = book["Policy Tests"]
    values = [[c.value for c in row] for row in sheet.iter_rows()]
    assert values[0][:4] == ["Rule", "Clause", "Result", "Reason"]
    assert values[1][:4] == ["BANK.RATING.001", "Policy p.40", "PASS", "OK"]
    assert values[3][2] == "MANUAL_REVIEW" and "reading A: PASS" in str(values[3][4])


@pytest.mark.unit
def test_limits_sheet_has_crore_amounts_as_numbers_and_the_bank_figures() -> None:
    book = _book()
    figures = {"bank.net_worth_rs": str(1000 * CRORE)}
    fill_policy_sheets(book, _rows(), figures)
    sheet = book["Limits and Headroom"]
    values = [[c.value for c in row] for row in sheet.iter_rows()]
    limit_row = next(r for r in values if r[0] == "Limit Internal IPO")
    assert [Decimal(str(v)) for v in limit_row[2:7]] == [
        Decimal(150),
        Decimal(100),
        Decimal(50),
        Decimal(20),
        Decimal(30),
    ]
    assert any(r[0] == "Net worth" and Decimal(str(r[1])) == Decimal(1000) for r in values)
    assert "crore" in str(values[0])


@pytest.mark.unit
def test_nothing_is_written_when_there_are_no_results_or_figures() -> None:
    book = _book()
    fill_policy_sheets(book, [], {})
    assert book["Policy Tests"].max_row == 1 and book["Limits and Headroom"].max_row == 1


@pytest.mark.unit
def test_policy_tests_sheet_adds_plain_words_for_each_check() -> None:
    from app.outputs.excel_policy import check_name

    assert check_name("IPO.MARKET_CAP.001") == "Market value after the issue meets the minimum"
    assert check_name("IPO.SOMETHING_NEW.001") == "Something New"
    book = _book()
    fill_policy_sheets(book, _rows(), {})
    values = [[c.value for c in row] for row in book["Policy Tests"].iter_rows()]
    assert values[0][5:8] == ["Check", "Outcome", "What it means"]
    assert values[1][6] == "Meets the rule" and values[1][7] == "Nothing to do."
