"""Column headers printed in pieces: a months line over a day-and-year line, and a spanning
group heading over bare years. Word positions copied from two real statement pages (synthetic
values)."""

from __future__ import annotations

from datetime import date

from app.reading.table_reader import read_tables
from app.reading.types import Word

LH = 8.0


def _w(text: str, x0: float, x1: float, top: float) -> Word:
    return Word(text=text, x0=x0, x1=x1, top=top, bottom=top + LH)


def _rows(top: float, edges: list[float], pitch: float = 10.9) -> list[Word]:
    out: list[Word] = []
    for n, label in enumerate(("Total equity", "Total liabilities", "Net worth")):
        y = top + n * pitch
        out.append(_w(label, 80.0, 80.0 + 4.0 * len(label), y))
        for k, edge in enumerate(edges):
            out.append(_w(f"{n + 1}{k + 1},234.56", edge - 30.0, edge, y))
    return out


def _periods(words: list[Word]) -> list[date | None]:
    tables = read_tables(words, page_index=0, page_width=595.0, page_height=842.0)
    assert tables, "no table read"
    return [c.period_end for c in tables[0].columns]


def test_months_line_over_day_and_year_line_dates_each_column() -> None:
    header = [
        _w("(in", 473.6, 483.6, 93.8),
        _w("₹", 486.0, 490.5, 93.8),
        _w("million", 492.7, 518.2, 93.8),
        _w("Particulars", 222.2, 264.1, 104.6),
        _w("As", 414.4, 424.4, 104.6),
        _w("at", 426.6, 433.9, 104.6),
        _w("September", 274.9, 316.4, 115.5),
        _w("September", 329.8, 370.4, 115.5),
        _w("March", 388.4, 413.9, 115.5),
        _w("March", 436.8, 462.3, 115.5),
        _w("March", 485.1, 510.7, 115.5),
        _w("30,2026", 280.2, 311.3, 125.8),
        _w("30,2025", 334.6, 365.5, 125.8),
        _w("31,2026", 386.0, 416.6, 125.8),
        _w("31,2025", 434.4, 465.0, 125.8),
        _w("31,2024", 482.6, 513.3, 125.8),
    ]
    words = header + _rows(136.7, [316.5, 370.6, 418.9, 467.3, 515.6])
    assert _periods(words) == [
        date(2026, 9, 30),
        date(2025, 9, 30),
        date(2026, 3, 31),
        date(2025, 3, 31),
        date(2024, 3, 31),
    ]


def test_spanning_group_headings_over_bare_years_date_each_column() -> None:
    header = [
        _w("Particulars", 132.1, 175.2, 73.8),
        _w("For", 252.3, 266.4, 73.8),
        _w("the", 268.6, 280.6, 73.8),
        _w("six", 282.8, 293.3, 73.8),
        _w("months", 295.6, 324.1, 73.8),
        _w("ended", 326.4, 349.2, 73.8),
        _w("Fiscal", 437.5, 460.0, 73.8),
        _w("September", 273.4, 314.8, 84.2),
        _w("30,", 317.1, 328.4, 84.2),
        _w("2026", 259.0, 277.1, 95.6),
        _w("2025", 324.7, 342.7, 95.6),
        _w("2026", 383.8, 401.9, 95.6),
        _w("2025", 438.5, 456.5, 95.6),
        _w("2024", 494.4, 512.4, 95.6),
    ]
    words = header + _rows(106.4, [295.6, 361.2, 413.6, 470.7, 525.4])
    assert _periods(words) == [
        date(2026, 9, 30),
        date(2025, 9, 30),
        date(2026, 3, 31),
        date(2025, 3, 31),
        date(2024, 3, 31),
    ]


def test_bare_year_is_left_undated_when_both_neighbours_would_fit() -> None:
    """Two different group headings could each claim the column: no guess."""
    header = [
        _w("Particulars", 132.1, 175.2, 73.8),
        _w("Fiscal", 252.0, 280.0, 73.8),
        _w("2026", 259.0, 277.1, 84.2),
        _w("2025", 383.8, 401.9, 84.2),
        _w("December", 470.0, 512.0, 73.8),
        _w("31,", 514.0, 525.0, 73.8),
        _w("2024", 494.4, 512.4, 84.2),
    ]
    words = header + _rows(98.0, [295.6, 413.6, 525.4])
    periods = _periods(words)
    assert periods[0] == date(2026, 3, 31)
    assert periods[2] == date(2024, 12, 31)
    assert periods[1] is None


def test_financial_year_heading_ends_on_march_31() -> None:
    from app.reading.periods import parse_period

    assert parse_period("Financial Year 2026 (Standalone)")[0] == date(2026, 3, 31)
    assert parse_period("Financial Year 2024-25")[0] == date(2025, 3, 31)


def test_duration_count_in_header_line_is_not_an_amount() -> None:
    """ "3 months period | Financial Year" over the years stays part of the header."""
    header = [
        _w("KPI", 80.2, 98.0, 189.0),
        _w("3", 208.0, 213.0, 189.0),
        _w("months", 215.5, 247.2, 189.0),
        _w("period", 249.7, 277.5, 189.0),
        _w("Financial", 301.3, 341.2, 189.0),
        _w("Year", 343.7, 364.8, 189.0),
        _w("Financial", 379.8, 419.7, 189.0),
        _w("Year", 422.2, 443.3, 189.0),
        _w("ended", 199.6, 225.1, 200.5),
        _w("June", 227.6, 248.1, 200.5),
        _w("30,", 250.6, 263.1, 200.5),
        _w("2026", 265.7, 285.7, 200.5),
        _w("2026", 321.8, 341.9, 200.5),
        _w("2025", 400.3, 420.4, 200.5),
    ]
    words = header + _rows(224.1, [287.6, 365.2, 444.6])
    assert _periods(words) == [date(2026, 6, 30), date(2026, 3, 31), date(2025, 3, 31)]
