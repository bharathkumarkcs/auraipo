"""Period-header layouts (Lane 1, step 3). SYNTHETIC header text, joined as the table reader joins it."""

# ruff: noqa: E501

from __future__ import annotations

from datetime import date

import pytest
from app.reading.periods import distinct_dates, parse_period
from app.reading.types import PeriodKind

pytestmark = pytest.mark.unit
FY, STUB, POINT = PeriodKind.FULL_YEAR, PeriodKind.STUB, PeriodKind.POINT


@pytest.mark.parametrize(
    ("header", "end", "kind"),
    [
        # headers split over several lines
        ("For the year ended March 31, 2026", date(2026, 3, 31), FY),
        ("For the year ended March 31,\n2026", date(2026, 3, 31), FY),
        ("For the\nyear ended\nMarch 31,\n2026", date(2026, 3, 31), FY),
        ("Year ended\n31 March\n2026", date(2026, 3, 31), FY),
        # "Year ended" on one line, the date on the next
        ("Year ended\nMarch 31, 2025", date(2025, 3, 31), FY),
        ("Year ended\n31.03.2025", date(2025, 3, 31), FY),
        ("Year ended\n31-03-25", date(2025, 3, 31), FY),
        # starred years and starred dates
        ("March 31, 2026*", date(2026, 3, 31), PeriodKind.UNKNOWN),
        ("Year ended March 31*, 2026", date(2026, 3, 31), FY),
        ("Year ended March 31, 2026 *", date(2026, 3, 31), FY),
        ("Fiscal 2025*", date(2025, 3, 31), FY),
        ("FY 2024-25*", date(2025, 3, 31), FY),
        # stub columns
        ("For the three months ended June 30, 2026", date(2026, 6, 30), STUB),
        ("Three months\nperiod ended\nJune 30, 2026", date(2026, 6, 30), STUB),
        ("For the stub period ended\n30 June 2026", date(2026, 6, 30), STUB),
        ("Six months ended 30-Sep-25", date(2025, 9, 30), STUB),
        # abbreviated months
        ("Year ended Mar 31, 2026", date(2026, 3, 31), FY),
        ("Year ended 31-Mar-26", date(2026, 3, 31), FY),
        ("As at 31 Mar 2025", date(2025, 3, 31), POINT),
        ("As at\n30-Jun-26", date(2026, 6, 30), POINT),
        # a range names one period: the end
        ("April 01, 2025 - March 31, 2026", date(2026, 3, 31), PeriodKind.UNKNOWN),
    ],
)
def test_layout_gives_period_end_and_kind(header: str, end: date, kind: PeriodKind) -> None:
    flat = " ".join(header.split())
    assert parse_period(flat)[0] == end
    assert parse_period(flat)[1] == kind


@pytest.mark.parametrize(
    ("header", "count"),
    [
        ("Year ended March 31, 2026 March 31, 2025", 2),
        ("Year ended 31-Mar-26 31-Mar-25", 2),
        ("Year ended March 31, 2026*", 1),
        ("Year ended\n31.03.26", 1),
        ("As at 31 Mar 2025 30 Jun 2025", 2),
    ],
)
def test_distinct_dates_counts_every_printed_date_once(header: str, count: int) -> None:
    assert distinct_dates(" ".join(header.split())) == count


# ---- table level: the same layouts through the table reader (SYNTHETIC words) ----
from app.reading.table_reader import read_tables  # noqa: E402
from tests.unit.reading.layout import EDGES, PITCH, row, w  # noqa: E402

_BODY = [
    ("Revenue from operations", ["3,679.94", "2,504.86", "2,525.44"]),
    ("Other income", ["83.59", "29.53", "20.86"]),
    ("Total income", ["3,763.53", "2,534.39", "2,546.30"]),
]


def _table(header_lines: list[list[str]], top: float = 100.0):
    """One header line per list; one cell per column (right-aligned on each column edge)."""
    words = []
    for line_no, cells in enumerate(header_lines):
        for edge, text in zip(EDGES[1:], cells, strict=False):
            if text:
                words.append(w(text, edge, top + line_no * PITCH))
    y = top + (len(header_lines) + 1) * PITCH
    for label, values in _BODY:
        words += row(y, label, values, edges=EDGES[1:])
        y += PITCH
    return read_tables(words, page_index=3, page_width=612, page_height=792)


def _ends(tables) -> list[date | None]:
    assert len(tables) == 1
    return [c.period_end for c in tables[0].columns]


def test_three_line_header_year_ended_then_day_month_then_year() -> None:
    tables = _table(
        [["Year ended", "Year ended", "Year ended"],
         ["March 31,", "March 31,", "March 31,"],
         ["2026", "2025", "2024"]]  # fmt: skip
    )

    assert _ends(tables) == [date(2026, 3, 31), date(2025, 3, 31), date(2024, 3, 31)]
    assert {c.kind for c in tables[0].columns} == {FY}


def test_stub_column_beside_year_columns_keeps_its_own_end_and_kind() -> None:
    tables = _table(
        [["Three months", "Year ended", "Year ended"],
         ["period ended", "March 31,", "March 31,"],
         ["June 30, 2026", "2026", "2025"]]  # fmt: skip
    )

    assert _ends(tables) == [date(2026, 6, 30), date(2026, 3, 31), date(2025, 3, 31)]
    assert [c.kind for c in tables[0].columns][0] is STUB


def test_starred_year_columns_still_resolve() -> None:
    tables = _table(
        [["Year ended March 31", "Year ended March 31", "Year ended March 31"],
         ["2026*", "2025*", "2024"]]  # fmt: skip
    )

    assert _ends(tables) == [date(2026, 3, 31), date(2025, 3, 31), date(2024, 3, 31)]


def test_hyphenated_two_digit_year_dates_are_columns() -> None:
    tables = _table([["31-Mar-26", "31-Mar-25", "31-Mar-24"]])

    assert _ends(tables) == [date(2026, 3, 31), date(2025, 3, 31), date(2024, 3, 31)]


@pytest.mark.parametrize(
    ("header", "end"),
    [
        ("Financial Year ended March 31st, 2025", date(2025, 3, 31)),
        ("Financial Year\nended March\n31st, 2024", date(2024, 3, 31)),
        ("Six months ended September 30th, 2026", date(2026, 9, 30)),
    ],
)
def test_month_first_dates_with_ordinal_day(header: str, end: date) -> None:
    assert parse_period(header)[0] == end
