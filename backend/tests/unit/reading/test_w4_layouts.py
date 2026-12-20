"""Wave 4 causes found on unseen filings (SYNTHETIC layouts): date headers, unit wording."""

from __future__ import annotations

from datetime import date

import pytest
from app.reading.table_reader import read_tables
from app.reading.types import PeriodKind
from app.reading.units import detect_unit
from tests.unit.reading.layout import EDGES, PITCH, label_words, row, w

pytestmark = pytest.mark.unit
BODY = [
    ("Revenue from operations", ["3,679.94", "2,504.86", "2,525.44"]),
    ("Other income", ["83.59", "29.53", "20.86"]),
    ("Total income", ["3,763.53", "2,534.39", "2,546.30"]),
]


def _page(header_words: list, top: float = 100.0):  # type: ignore[no-untyped-def]
    words = list(header_words)
    y = top + 4 * PITCH
    for label, values in BODY:
        words += row(y, label, values, edges=EDGES[1:])
        y += PITCH
    return read_tables(words, page_index=3, page_width=612, page_height=792)


def _day_first_header(top: float = 100.0) -> list:  # type: ignore[no-untyped-def]
    words = [
        *label_words("Particulars", top + PITCH),
        *label_words("Note", top + PITCH, x0=300.0),
    ]
    for edge, year in zip(EDGES[1:], (2026, 2025, 2024), strict=True):
        words += [
            w("Year", edge - 20, top, x0=edge - 44),
            w("ended", edge, top),
            w("31", edge - 36, top + PITCH),
            w("March", edge - 20, top + PITCH),
            w(str(year), edge, top + PITCH),
        ]
    return words


def test_day_numbers_in_a_two_line_date_header_are_not_amounts() -> None:
    tables = _page(_day_first_header())
    assert len(tables) == 1
    columns = tables[0].columns
    assert [c.period_end for c in columns] == [
        date(2026, 3, 31),
        date(2025, 3, 31),
        date(2024, 3, 31),
    ]
    assert all(c.kind is PeriodKind.FULL_YEAR for c in columns)
    assert [r.label for r in tables[0].rows] == [
        "Revenue from operations",
        "Other income",
        "Total income",
    ]


def _month_first_header(top: float = 100.0) -> list:  # type: ignore[no-untyped-def]
    words = [*label_words("Particulars", top + PITCH)]
    for edge, year in zip(EDGES[1:], (2026, 2025, 2024), strict=True):
        words += [
            w("Fiscal", edge - 20, top, x0=edge - 44),
            w("year", edge, top),
            w("March", edge - 36, top + PITCH),
            w("31,", edge - 20, top + PITCH),
            w(str(year), edge, top + PITCH),
        ]
    return words


def test_month_first_two_line_header_gives_the_period() -> None:
    columns = _page(_month_first_header())[0].columns
    assert [c.period_end for c in columns] == [
        date(2026, 3, 31),
        date(2025, 3, 31),
        date(2024, 3, 31),
    ]


@pytest.mark.parametrize(
    "caption",
    [
        "(All amounts in Rupees lakhs, unless otherwise stated)",
        "(Amounts in Rs. Lakhs, except per share data)",
        "(Rupees in lakhs)",
        "(All amounts are in Indian Rupees in Million)",
        "(Amounts in INR Crore)",
    ],
)
def test_unit_wording_with_the_word_rupees_is_read(caption: str) -> None:
    assert detect_unit([caption]).scale is not None


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("For the Period/Year ended on 30-09-2025", date(2025, 9, 30)),
        ("As at 31.03.2025", date(2025, 3, 31)),
        ("Year ended 31/03/2024", date(2024, 3, 31)),
    ],
)
def test_numeric_day_month_year_dates_are_periods(header: str, expected: date) -> None:
    from app.reading.periods import parse_period

    assert parse_period(header)[0] == expected


def test_a_date_inside_a_longer_number_is_not_a_period() -> None:
    from app.reading.periods import parse_period

    assert parse_period("Reference 130-09-20250")[0] is None


def _stacked_header(top: float = 100.0) -> list:  # type: ignore[no-untyped-def]
    """Four lines per column: "Year" / "ended 31" / "March" / "2026" (day number ends a line)."""
    words = [*label_words("Particulars", top + 2 * PITCH)]
    for edge, year in zip(EDGES[1:], (2026, 2025, 2024), strict=True):
        words += [
            w("Year", edge - 8, top, x0=edge - 30),
            w("ended", edge - 14, top + PITCH, x0=edge - 44),
            w("31", edge, top + PITCH),
            w("March", edge - 4, top + 2 * PITCH, x0=edge - 30),
            w(str(year), edge, top + 3 * PITCH),
        ]
    return words


def test_day_number_ending_the_first_header_line_is_not_an_amount() -> None:
    tables = _page(_stacked_header())
    assert len(tables) == 1
    assert [c.period_end for c in tables[0].columns] == [
        date(2026, 3, 31),
        date(2025, 3, 31),
        date(2024, 3, 31),
    ]


def test_footnote_star_after_the_month_does_not_hide_the_date() -> None:
    from app.reading.periods import parse_period

    assert parse_period("Key Financial Performance September* 30, 2025")[0] == date(2025, 9, 30)


def test_a_date_range_header_ends_on_the_later_date() -> None:
    from app.reading.periods import distinct_dates, parse_period

    text = "Stub Period (April 01, 2026- June 30, 2026)"
    assert parse_period(text)[0] == date(2026, 6, 30)
    assert distinct_dates(text) == 1


def test_two_separate_dates_are_still_two_dates() -> None:
    from app.reading.periods import distinct_dates

    assert distinct_dates("March 31, 2026 March 31, 2025") == 2


def test_a_ratio_table_with_a_net_worth_row_is_read_as_a_summary() -> None:
    from app.extract.statements import Statement, detect_statement

    rows = [
        ("Net Worth", ["2,124.92", "2,023.99", "1,452.33"]),
        ("Return on equity (%)", ["4.78", "5.48", "5.45"]),
        ("Debt equity ratio (times)", ["0.30", "0.45", "0.80"]),
    ]
    words = [*label_words("Ratios", 100.0)]
    for edge, year in zip(EDGES[1:], (2026, 2025, 2024), strict=True):
        words += [w("March", edge - 4, 100.0, x0=edge - 28), w(str(year), edge, 111.0)]
    y = 144.0
    for label, values in rows:
        words += row(y, label, values, edges=EDGES[1:])
        y += PITCH
    table = read_tables(words, page_index=1, page_width=612, page_height=792)[0]
    assert detect_statement(table) is Statement.SUMMARY


def _lead_in_header(top: float = 100.0) -> list:  # type: ignore[no-untyped-def]
    """ "For the year ended March 31" sits over the label column; the columns carry bare years."""
    words = [
        w("For", 60, top, x0=40),
        w("the", 80, top, x0=64),
        w("year", 100, top, x0=84),
        w("ended", 130, top, x0=104),
        w("March", 160, top, x0=134),
        w("31", 180, top, x0=164),
    ]
    for edge, year in zip(EDGES[1:], (2026, 2025, 2024), strict=True):
        words.append(w(str(year), edge, top + PITCH))
    return words


def test_bare_year_columns_take_the_year_ended_lead_in_of_the_header() -> None:
    tables = _page(_lead_in_header())
    assert len(tables) == 1
    columns = tables[0].columns
    assert [c.period_end for c in columns] == [
        date(2026, 3, 31),
        date(2025, 3, 31),
        date(2024, 3, 31),
    ]
    assert all(c.kind is PeriodKind.FULL_YEAR for c in columns)


def test_a_starred_year_after_the_day_keeps_the_date_header_out_of_the_amounts() -> None:
    top = 100.0
    words = [*label_words("Particulars", top + PITCH)]
    heads = (
        ("September", "30,", "2025*"),
        ("March", "31,", "2025"),
        ("March", "31,", "2024"),
    )
    for edge, (month, day, year) in zip(EDGES[1:], heads, strict=True):
        words += [
            w("Period", edge - 20, top, x0=edge - 44),
            w("ended", edge, top),
            w(month, edge - 36, top + PITCH),
            w(day, edge - 20, top + PITCH),
            w(year, edge, top + PITCH),
        ]
    columns = _page(words)[0].columns
    assert columns[0].period_end == date(2025, 9, 30)
