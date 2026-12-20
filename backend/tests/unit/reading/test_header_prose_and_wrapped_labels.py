"""Table reader: prose above a table is not header text; a label wrapped after a connector word is
joined to the row below it (SYNTHETIC layouts, shapes only)."""

from __future__ import annotations

from datetime import date

import pytest
from app.reading.table_reader import read_tables
from tests.unit.reading.layout import EDGES, PITCH, label_words, row, w

pytestmark = pytest.mark.unit


def _prose_then_table() -> list:
    top = 100.0
    words = [
        # a paragraph that names other dates, spread across the page width
        *label_words(
            "The following table summarizes our cash flows in the period ending June 30,2026"
            " and Fiscal"
            " 2026, Fiscal 2025",
            top,
        ),
        *label_words(
            "and Fiscal 2024, as per the Restated Financial Information of the Company for"
            " the periods",
            top + PITCH,
        ),
        *label_words("Information:", top + 2 * PITCH),
        *label_words("Particulars", top + 3 * PITCH),
        *label_words("June 30, 2026", top + 3 * PITCH, x0=EDGES[1] - 52),
        *label_words("March 31,", top + 3 * PITCH, x0=EDGES[2] - 36),
        *label_words("March 31,", top + 3 * PITCH, x0=EDGES[3] - 36),
        w("2026", EDGES[2], top + 4 * PITCH),
        w("2025", EDGES[3], top + 4 * PITCH),
    ]
    y = top + 5 * PITCH
    words += row(
        y, "Net cash from operating activities", ["167.51", "(1,390.72)", "(8.10)"], edges=EDGES[1:]
    )
    words += row(
        y + PITCH,
        "Net cash from investing activities",
        ["(35.16)", "(218.45)", "(46.10)"],
        edges=EDGES[1:],
    )
    words += row(
        y + 2 * PITCH,
        "Net cash from financing activities",
        ["(167.51)", "303.25", "1,178.53"],
        edges=EDGES[1:],
    )
    return words


def test_prose_above_particulars_line_is_not_read_as_header() -> None:
    tables = read_tables(_prose_then_table(), page_index=0, page_width=612, page_height=792)
    assert len(tables) == 1
    assert [c.period_end for c in tables[0].columns] == [
        date(2026, 6, 30),
        date(2026, 3, 31),
        date(2025, 3, 31),
    ]


def test_label_wrapped_after_connector_joins_the_numbers_row() -> None:
    top = 100.0
    words = [
        *label_words("Particulars", top),
        w("2026", EDGES[1], top),
        w("2025", EDGES[2], top),
        w("2024", EDGES[3], top),
    ]
    words += row(
        top + 2 * PITCH,
        "Cash generated from operations",
        ["318.60", "(958.14)", "348.17"],
        edges=EDGES[1:],
    )
    words += label_words("Net Cash generated from", top + 3 * PITCH)
    words += row(
        top + 4 * PITCH,
        "Operating Activities (A)",
        ["167.51", "(1,390.72)", "(8.10)"],
        edges=EDGES[1:],
    )
    words += row(
        top + 5 * PITCH,
        "Net cash from investing activities",
        ["(35.16)", "(218.45)", "(46.10)"],
        edges=EDGES[1:],
    )
    tables = read_tables(words, page_index=0, page_width=612, page_height=792)
    labels = [r.label for r in tables[0].rows]
    assert "Net Cash generated from Operating Activities (A)" in labels


def test_numbers_on_first_label_line_and_uppercase_continuation_is_joined() -> None:
    top = 100.0
    words = [
        *label_words("Particulars", top),
        w("2026", EDGES[1], top),
        w("2025", EDGES[2], top),
        w("2024", EDGES[3], top),
    ]
    words += row(
        top + 2 * PITCH,
        "Cash generated from operations",
        ["318.60", "(958.14)", "348.17"],
        edges=EDGES[1:],
    )
    words += row(
        top + 3 * PITCH,
        "Net Cash generated from",
        ["167.51", "(1,390.72)", "(8.10)"],
        edges=EDGES[1:],
    )
    words += label_words("Operating Activities (A)", top + 4 * PITCH)
    words += row(
        top + 5 * PITCH, "Interest and other Non-", ["1.11", "2.07", "1.57"], edges=EDGES[1:]
    )
    words += label_words("Operating Income", top + 6 * PITCH)
    words += row(
        top + 7 * PITCH,
        "Net cash from investing activities",
        ["(35.16)", "(218.45)", "(46.10)"],
        edges=EDGES[1:],
    )
    tables = read_tables(words, page_index=0, page_width=612, page_height=792)
    labels = [r.label for r in tables[0].rows]
    assert "Net Cash generated from Operating Activities (A)" in labels
    assert "Interest and other Non- Operating Income" in labels
    assert "Net cash from investing activities" in labels


def test_numeric_dates_printed_close_together_stay_in_their_own_columns() -> None:
    top = 100.0
    words = [*label_words("SUMMARY OF RESTATED FINANCIAL STATEMENTS:", top - 2 * PITCH)]
    words += label_words("Particulars", top)
    for edge, text in zip(
        EDGES, ("30-09-2026", "31-03-2026", "31-03-2025", "31-03-2024"), strict=True
    ):
        words.append(w(text, edge + 11, top, x0=edge + 11 - 59))  # dates end right of the numbers
    y = top + PITCH
    for label, values in (
        ("Share Capital", ["1,555.95", "1,555.95", "141.45", "141.45"]),
        ("Net Worth", ["4,515.60", "4,204.81", "3,063.96", "2,256.57"]),
        ("Revenue", ["3,156.47", "9,652.25", "9,179.42", "8,653.92"]),
    ):
        words += row(y, label, values)
        y += PITCH
    words += row(y, "Face Value per equity share", ["10.00"] * 4, edges=tuple(e - 5 for e in EDGES))
    tables = read_tables(words, page_index=0, page_width=612, page_height=792)
    assert [c.period_end for c in tables[0].columns] == [
        date(2026, 9, 30),
        date(2026, 3, 31),
        date(2025, 3, 31),
        date(2024, 3, 31),
    ]
