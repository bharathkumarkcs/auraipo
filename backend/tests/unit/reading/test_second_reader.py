"""Blind deterministic second reader: text lines vs the table path; disagreement is flagged
(SYNTHETIC).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.reading.periods import dates_in_order
from app.reading.pipeline import ExtractedCandidate
from app.reading.second_reader import (
    AGREE,
    DISAGREE,
    apply_second_reader,
    read_page_terms,
)

pytestmark = pytest.mark.unit

PAGE = (
    "Restated Statement of Profit and Loss\n"
    "(All amounts in ₹ lakhs)\n"
    "Particulars Note For the year ended For the year ended For the year ended\n"
    "March 31, 2026 March 31, 2025 March 31, 2024\n"
    "Revenue from operations 21 1,200.50 1,000.25 800.10\n"
    "Total income 1,250.00 1,040.00 820.00\n"
    "Restated profit for the year 120.00 100.00 (5.50)\n"
    "Diluted (in ₹) 1.20 1.00 (0.06)\n"
)


def _cand(key: str, end: date, value: str, page: int = 0) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key=key, kind="financial", status="FOUND", value_decimal=Decimal(value),
        value_text=None, period_key=f"FULL_YEAR:{end.isoformat()}", period_end=end, scope=None,
        unit_scale=5, page_index0=page, box=None, excerpt="x", confidence=Decimal("0.9"),
    )  # fmt: skip


def test_dates_in_order_reads_header_dates_left_to_right() -> None:
    assert dates_in_order("as at 31-Mar-26 and March 31, 2025 then 31 March 2024") == [
        date(2026, 3, 31),
        date(2025, 3, 31),
        date(2024, 3, 31),
    ]


def test_reads_terms_by_line_and_maps_last_numbers_to_header_dates() -> None:
    terms = read_page_terms(PAGE)
    assert terms[("fin.revenue_from_operations", date(2026, 3, 31))] == Decimal("1200.50")
    assert terms[("fin.pat", date(2024, 3, 31))] == Decimal("-5.50")
    assert terms[("fin.eps_diluted", date(2025, 3, 31))] == Decimal("1.00")
    assert terms[("fin.total_income", date(2025, 3, 31))] == Decimal("1040.00")


def test_line_with_fewer_numbers_than_dates_is_not_read() -> None:
    page = PAGE + "Profit after tax 9.99\n"
    terms = read_page_terms(page)
    assert terms[("fin.pat", date(2026, 3, 31))] == Decimal("120.00")


def test_agreement_and_disagreement_are_flagged_never_changed() -> None:
    right = _cand("fin.revenue_from_operations", date(2026, 3, 31), "1200.50")
    wrong = _cand("fin.pat", date(2025, 3, 31), "120.00")  # read from the wrong column
    elsewhere = _cand("fin.pat", date(2025, 3, 31), "100.00", page=1)  # no second reading there
    out, disagreements = apply_second_reader([right, wrong, elsewhere], [PAGE, "blank"])
    assert AGREE in out[0].flags and out[0].value_decimal == Decimal("1200.50")
    assert DISAGREE in out[1].flags and out[1].value_decimal == Decimal("120.00")
    assert out[1].confidence <= Decimal("0.30")
    assert out[2].flags == ()
    assert [d.key for d in disagreements] == ["fin.pat"]
    assert disagreements[0].second_value == Decimal("100.00")


def test_alias_keys_of_the_table_path_are_compared() -> None:
    cfo_page = (
        "Restated Statement of Cash Flows\n"
        "Particulars Year ended March 31, 2026 Year ended March 31, 2025\n"
        "Net cash generated from operating activities (A) 55.00 (12.25)\n"
    )
    cand = _cand("cf.net_cash_operating", date(2025, 3, 31), "-12.25")
    out, _ = apply_second_reader([cand], [cfo_page])
    assert AGREE in out[0].flags


def test_stub_and_split_year_header_reads_all_four_columns() -> None:
    """SYNTHETIC: 'period ended June 30, 2026' then 'year ended March 31,' over '2026 2025 2024'."""
    page = "\n".join(
        [
            "Summary of restated consolidated statement of profit and loss",
            "Particulars For the period",
            "ended June 30,",
            "2026",
            "For the year ended March 31,",
            "2026 2025 2024",
            "Revenue from Operations 11.11 222.22 333.33 444.44",
        ]
    )
    terms = read_page_terms(page)
    assert terms[("fin.revenue_from_operations", date(2026, 6, 30))] == Decimal("11.11")
    assert terms[("fin.revenue_from_operations", date(2026, 3, 31))] == Decimal("222.22")
    assert terms[("fin.revenue_from_operations", date(2024, 3, 31))] == Decimal("444.44")


def test_prose_dates_above_the_table_do_not_reorder_the_columns() -> None:
    """SYNTHETIC: a paragraph naming the March years sits above a June + March header."""
    page = "\n".join(
        [
            "The audited statements for the financial years ended March 31,",
            "2026, March 31, 2025, and March 31, 2024 are available on the website.",
            "Particulars",
            "As at and for the",
            "three months",
            "ended June 30,",
            "2026*",
            "As at and for the Fiscal ended",
            "March 31,",
            "2026",
            "March 31,",
            "2025",
            "March 31,",
            "2024",
            "Net Worth (in million) 1,111.11 2,222.22 3,333.33 4,444.44",
        ]
    )
    terms = read_page_terms(page)
    assert terms[("fin.net_worth", date(2026, 6, 30))] == Decimal("1111.11")
    assert terms[("fin.net_worth", date(2024, 3, 31))] == Decimal("4444.44")
