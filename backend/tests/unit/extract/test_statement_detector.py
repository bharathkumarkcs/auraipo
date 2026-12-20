"""Statement detector (P&L, balance sheet, cash flow) by heading, marker rows and column structure.

Headings and labels are SYNTHETIC short strings shaped like the variants in
reports/bench/blind_diagnosis.md (F1 to F3). No company name or value is used to decide anything.
"""

from __future__ import annotations

import pytest
from app.extract.financials import Statement, detect_statement
from app.extract.statements import classify_heading, page_statement, statement_pages
from app.reading.table_reader import read_tables
from app.reading.types import Table, Word
from tests.unit.reading.layout import EDGES, PITCH, label_words, row, w

PERIOD_EDGES = EDGES[1:]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("RESTATED CONSOLIDATED STATEMENT OF ASSETS AND LIABILITIES", Statement.BS),
        ("RESTATED SUMMARY STATEMENT OF ASSET AND LIABILITIES", Statement.BS),
        (
            "Annexure I : Restated Consolidated Statement of Assets and Liabilities",
            Statement.BS,
        ),
        (
            "Annexure I - Restated Standalone Statement of Assets & Liabilities",
            Statement.BS,
        ),
        ("Restated Balance Sheet", Statement.BS),
        (
            "SUMMARY OF RESTATED CONSOLIDATED STATEMENT OF PROFIT AND LOSS",
            Statement.PNL,
        ),
        (
            "Restated Consolidated Statement of Profit and Loss "
            "(including Other Comprehensive Income)",
            Statement.PNL,
        ),
        ("RESTATED CONSOLIDATED CASH FLOW STATEMENT", Statement.CF),
        ("Annexure III - Restated Consolidated Statement of Cash Flows", Statement.CF),
        ("RESTATED SUMMARY STATEMENT OF CASH FLOWS", Statement.CF),
        ("Restated Consolidated Statement of Changes in Equity", Statement.UNKNOWN),
        (
            "Notes to Restated Consolidated Financial Statements 3 - 41",
            Statement.UNKNOWN,
        ),
        (
            "1. The above statement of cash flow from operating activities has been prepared",
            Statement.UNKNOWN,
        ),
        (
            "Our restated statement of profit and loss for the last three years shows growth",
            Statement.UNKNOWN,
        ),
        ("CASH FLOWS", Statement.UNKNOWN),
        ("Balance Sheet as at March 31, 2026", Statement.BS),
        (
            "Restated Statement of Profit and Loss for the year ended March 31, 2026",
            Statement.PNL,
        ),
        ("Restated Statement of Cash Flows (Continued)", Statement.CF),
        # a title phrase inside another line is not a heading
        ("Balance Sheet Items", Statement.UNKNOWN),
        ("balance sheet)", Statement.UNKNOWN),
        ("Statement of profit and loss:", Statement.UNKNOWN),
        ("Profit and Loss account (V) 1,234.56 2,345.67 3,456.78", Statement.UNKNOWN),
        (
            "Balance Sheet Reconciliation 31st March 2026 31st March 2025",
            Statement.UNKNOWN,
        ),
    ],
)
def test_heading_variants(line: str, expected: Statement) -> None:
    assert classify_heading(line) is expected


def _table(
    labels: list[str],
    caption: list[str] | None = None,
    header: list[Word] | None = None,
) -> Table:
    words: list[Word] = []
    y = 60.0
    for text in caption or []:
        words += label_words(text, y)
        y += PITCH
    words += header or []
    y += 3 * PITCH
    for label in labels:
        words += row(y, label, ["1.00", "2.00", "3.00"], PERIOD_EDGES)
        y += PITCH
    (table,) = read_tables(words, page_index=1, page_width=612, page_height=792)
    return table


@pytest.mark.unit
@pytest.mark.parametrize(
    ("labels", "expected"),
    [
        (
            ["Depreciation", "VI Net Cash from Operating Activities", "Interest paid"],
            Statement.CF,
        ),
        (
            [
                "Restated profit before tax",
                "Net cash flows generated from operating activities (A)",
                "Finance costs",
            ],
            Statement.CF,
        ),  # fmt: skip
        (
            [
                "Interest income",
                "Net cash flow generated from/(used in) operating activities (A)",
                "Taxes paid",
            ],
            Statement.CF,
        ),  # fmt: skip
        (
            ["Inventories", "Trade receivables", "Total - Non-current assets"],
            Statement.BS,
        ),
        (
            ["Share capital", "Reserves", "(1) Total Equity and Liabilities"],
            Statement.BS,
        ),
        (["Cost of materials", "I Total Income", "Other expenses"], Statement.PNL),
    ],
)
def test_marker_rows_with_enumerators_and_wording_variants(
    labels: list[str], expected: Statement
) -> None:
    assert detect_statement(_table(labels)) is expected


@pytest.mark.unit
def test_heading_in_the_caption_decides_when_no_marker_row_is_present() -> None:
    caption = ["Annexure III - Restated Consolidated Statement of Cash Flows",
               "(All amounts in INR lakhs, unless otherwise stated)"]  # fmt: skip
    table = _table(["Depreciation", "Interest paid", "Taxes paid"], caption=caption)

    assert detect_statement(table) is Statement.CF
    assert table.caption[0].startswith("Annexure III")


@pytest.mark.unit
def test_point_in_time_columns_with_asset_lines_mean_balance_sheet() -> None:
    header = [
        *label_words("As at March 31,", 60.0 + PITCH, x0=PERIOD_EDGES[0] - 60),
        *label_words("As at March 31,", 60.0 + PITCH, x0=PERIOD_EDGES[1] - 60),
        *label_words("As at March 31,", 60.0 + PITCH, x0=PERIOD_EDGES[2] - 60),
        w("2026", PERIOD_EDGES[0], 60.0 + 2 * PITCH),
        w("2025", PERIOD_EDGES[1], 60.0 + 2 * PITCH),
        w("2024", PERIOD_EDGES[2], 60.0 + 2 * PITCH),
    ]
    table = _table(["Non-current assets", "Loans", "Other financial liabilities"], header=header)

    assert detect_statement(table) is Statement.BS


@pytest.mark.unit
def test_unknown_stays_unknown() -> None:
    assert detect_statement(_table(["Apples", "Pears", "Plums"])) is Statement.UNKNOWN


NUMBERS = "\n".join(f"Line item {i} 1,{i}00 2,{i}00 3,{i}00" for i in range(1, 10))


@pytest.mark.unit
def test_page_heading_anywhere_with_unit_and_numbers_is_a_statement_page() -> None:
    unit = "Rs in Millions (Unless Otherwise Stated)"
    text = f"{unit}\n{NUMBERS}\nAnnexure II : Restated Statement of Profit and Loss"

    assert page_statement(text) is Statement.PNL


@pytest.mark.unit
@pytest.mark.parametrize(
    "text",
    [
        f"Restated Statement of Profit and Loss\n{NUMBERS}",  # no unit statement
        # a contents page: headings with page numbers, no amount lines
        "(₹ in million)\nRestated Statement of Cash Flows 312\nRestated Balance Sheet 310",
        f"(₹ in million)\nNotes to Restated Consolidated Financial Statements\n{NUMBERS}",
    ],
)
def test_pages_without_unit_numbers_or_heading_are_not_statement_pages(
    text: str,
) -> None:
    assert page_statement(text) is Statement.UNKNOWN


@pytest.mark.unit
def test_continuation_page_follows_a_statement_page_by_its_marker_rows() -> None:
    first = f"(₹ in lakhs)\nRestated Summary Statement of Cash Flows\n{NUMBERS}"
    cont = "\n".join(
        [
            "Interest paid (226.08) (531.59) (483.17)",
            "VIII Net Cash from Financing Activities 1.00 2.00 3.00",
            "X Cash and Cash Equivalents at the end of the year 4.00 5.00 6.00",
        ]
    )
    prose = "Net cash from operating activities was ₹ 10 million in Fiscal 2025 1.00 2.00"

    assert statement_pages([prose, first, cont, prose]) == {
        1: Statement.CF,
        2: Statement.CF,
    }


@pytest.mark.unit
def test_continuation_table_inherits_the_unit_of_the_matching_table_before_it() -> None:
    from app.extract.financials import resolve_periods

    def dated(top: float) -> list[Word]:
        out: list[Word] = []
        for year, edge in zip(("2026", "2025", "2024"), PERIOD_EDGES, strict=True):
            out += label_words(f"March 31, {year}", top, x0=edge - 60)
        return out

    caption = ["Restated Statement of Cash Flows", "(Rs in lakhs)"]
    first = _table(["Depreciation", "Interest paid", "Taxes paid"], caption=caption,
                   header=dated(60.0 + 2 * PITCH))  # fmt: skip
    cont = _table(["Loans repaid", "Dividend paid", "Net cash from financing activities"],
                  header=dated(60.0 + 2 * PITCH)).model_copy(update={"pages": (2,)})  # fmt: skip
    assert first.unit.scale is not None and cont.unit.scale is None

    resolved = resolve_periods([first, cont])

    assert resolved[1].unit.scale == first.unit.scale
