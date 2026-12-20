"""Synthetic-statement tests for A26: Schedule III / cash-flow labels, subtotals, unprinted rows."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.extract.field_dictionary import load_field_dictionary
from app.extract.financials import NO_MAPPING, Statement, extract_financials, map_label
from app.extract.prediction_export import build_financial_predictions
from app.reading.table_reader import read_tables
from app.reading.types import Word
from tests.unit.reading.layout import EDGES, PITCH, label_words, row, w

ROOT = Path(__file__).resolve().parents[4]
DICT_PATH = ROOT / "fields" / "field_dictionary.yaml"


def _heading_words(y: float, text: str, x0: float = 60.0) -> list[Word]:
    return label_words(text, y, x0=x0)


def _date_headers(y: float) -> list[Word]:
    return [
        w("March 31,", EDGES[1], y),
        w("2025", EDGES[1], y + 9.0),
        w("March 31,", EDGES[2], y),
        w("2024", EDGES[2], y + 9.0),
        w("March 31,", EDGES[3], y),
        w("2023", EDGES[3], y + 9.0),
    ]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("label", "statement", "expected"),
    [
        ("(e) Loans", Statement.BS, "fin.loans"),
        (
            "(d) Borrowings (other than debt securities)",
            Statement.BS,
            "fin.borrowings_other_than_debt_securities",
        ),
        (
            "(d) Depreciation, amortization and impairment",
            Statement.PNL,
            "fin.depreciation_amortisation",
        ),
        ("Purchase of fixed assets", Statement.CF, "fin.capex"),
        (
            "Net (decrease)/increase in cash and cash equivalents (A+B+C)",
            Statement.CF,
            "fin.net_change_cash",
        ),
        (
            "Cash and cash equivalents as at the end of the year *",
            Statement.CF,
            "fin.cash_end_of_period",
        ),
    ],
)
def test_case_a_printed_schedule_iii_and_cash_flow_labels_map(
    label: str, statement: Statement, expected: str
) -> None:
    assert map_label(label, statement) == expected


@pytest.mark.unit
def test_case_b_unlabelled_subtotals_require_nearby_printed_heading_and_exact_sum() -> None:
    words: list[Word] = []
    # Header with two period columns matching EDGES[1:]
    words += _heading_words(50.0, "Restated Consolidated Statement of Assets and Liabilities")
    words += _heading_words(65.0, "(in INR million)")
    words += _date_headers(80.0)

    y = 110.0
    lines: list[tuple[str, str, list[str] | None]] = [
        ("heading", "1 Financial Assets", None),
        ("row", "(a) Cash and cash equivalents", ["100.0", "80.0", "60.0"]),
        ("row", "(e) Loans", ["900.0", "720.0", "540.0"]),
        ("row", "", ["1,000.0", "800.0", "600.0"]),
        ("heading", "2 Non-Financial Assets", None),
        ("row", "(c) Property, plant and equipment", ["200.0", "150.0", "100.0"]),
        ("row", "", ["200.0", "150.0", "100.0"]),
        ("row", "TOTAL ASSETS", ["1,200.0", "950.0", "700.0"]),
        ("heading", "3 Financial Liabilities", None),
        ("row", "(c) Debt securities", ["400.0", "300.0", "200.0"]),
        (
            "row",
            "(d) Borrowings (other than debt securities)",
            ["300.0", "250.0", "180.0"],
        ),
        ("row", "", ["700.0", "550.0", "380.0"]),
        ("heading", "4 Non-Financial Liabilities", None),
        ("row", "(b) Provisions", ["100.0", "80.0", "70.0"]),
        ("row", "", ["100.0", "80.0", "70.0"]),
        ("heading", "5 Equity", None),
        ("row", "(a) Equity share capital", ["150.0", "120.0", "100.0"]),
        ("row", "(b) Other equity", ["250.0", "200.0", "150.0"]),
        ("row", "", ["400.0", "320.0", "250.0"]),
        ("row", "TOTAL LIABILITIES AND EQUITY", ["1,200.0", "950.0", "700.0"]),
    ]
    for kind, label, vals in lines:
        if kind == "heading":
            words += _heading_words(y, label)
        else:
            assert vals is not None
            words += row(y, label, vals, EDGES[1:])
        y += PITCH

    tables = read_tables(words, page_index=5, page_width=612, page_height=792)
    result = extract_financials(tables)
    by_kp = {(c.key, c.period_end): c.value for c in result.candidates}

    p = date(2025, 3, 31)
    assert by_kp[("fin.total_financial_assets", p)] == Decimal("1000.0")
    assert by_kp[("fin.total_non_financial_assets", p)] == Decimal("200.0")
    assert by_kp[("fin.total_financial_liabilities", p)] == Decimal("700.0")
    assert by_kp[("fin.total_non_financial_liabilities", p)] == Decimal("100.0")
    assert by_kp[("bs.total_equity", p)] == Decimal("400.0")
    assert "" not in {u.label for u in result.unmapped}


@pytest.mark.unit
def test_case_b_unlabelled_row_without_matching_heading_or_sum_stays_unmapped() -> None:
    words: list[Word] = []
    words += _heading_words(50.0, "Restated Consolidated Statement of Assets and Liabilities")
    words += _heading_words(65.0, "(in INR million)")
    words += _date_headers(80.0)

    # No section heading printed -> unlabelled row must never be guessed
    words += row(100.0, "TOTAL ASSETS", ["500.0", "400.0", "300.0"], EDGES[1:])
    words += row(114.0, "TOTAL LIABILITIES", ["300.0", "250.0", "200.0"], EDGES[1:])
    words += row(128.0, "", ["200.0", "150.0", "100.0"], EDGES[1:])
    # Printed heading present, but numbers do NOT equal the section sum -> stays unmapped
    words += _heading_words(142.0, "5 Equity")
    words += row(156.0, "(a) Equity share capital", ["100.0", "80.0", "60.0"], EDGES[1:])
    words += row(170.0, "", ["999.0", "80.0", "60.0"], EDGES[1:])

    tables = read_tables(words, page_index=6, page_width=612, page_height=792)
    result = extract_financials(tables)

    assert "bs.total_equity" not in {c.key for c in result.candidates}
    assert [(u.label, u.status) for u in result.unmapped] == [
        ("", NO_MAPPING),
        ("", NO_MAPPING),
    ]


@pytest.mark.unit
def test_case_c_unprinted_row_produces_no_candidate_and_exports_not_disclosed() -> None:
    words: list[Word] = []
    words += _heading_words(50.0, "Restated Consolidated Statement of Assets and Liabilities")
    words += _heading_words(65.0, "(in INR million)")
    words += _date_headers(80.0)
    words += row(100.0, "Property, plant and equipment", ["200.0", "150.0", "100.0"], EDGES[1:])
    words += row(114.0, "Total assets", ["200.0", "150.0", "100.0"], EDGES[1:])
    words += row(128.0, "Total equity and liabilities", ["200.0", "150.0", "100.0"], EDGES[1:])

    tables = read_tables(words, page_index=7, page_width=612, page_height=792)
    result = extract_financials(tables)

    assert "fin.loans" not in {c.key for c in result.candidates}

    preds = build_financial_predictions(
        [
            {
                "id": "SYN-MISS",
                "key": "fin.loans",
                "period": "2025-03-31",
                "pdf_page_index0": "7",
            }
        ],
        result.candidates,
        include_unprinted=True,
    )
    assert preds["SYN-MISS"]["status"] == "NOT_DISCLOSED"
    assert preds["SYN-MISS"]["value"] == "NOT_DISCLOSED"


@pytest.mark.unit
def test_field_dictionary_covers_closing_schedule_iii_and_cash_flow_keys() -> None:
    dictionary = load_field_dictionary(DICT_PATH)
    for key in (
        "fin.loans",
        "fin.borrowings_other_than_debt_securities",
        "fin.cash_end_of_period",
        "fin.net_change_cash",
        "fin.total_financial_assets",
        "fin.total_non_financial_assets",
        "fin.total_financial_liabilities",
        "fin.total_non_financial_liabilities",
    ):
        assert key in dictionary, f"missing dictionary key: {key}"
