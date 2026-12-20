"""AC-RD-5 / P2.8: Tonbo RHP benchmark pages (0-based 93 and 333) reproduce baseline rows.

Baseline (PyMuPDF, Playbook P2.8): revenue from operations 360.08 / 3,626.48 / 4,690.80 / 4,281.89.
The PDF is git-ignored; tests skip when it is absent (tools/fetch_samples.py re-downloads it).
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from app.reading.pdf import PdfFile
from app.reading.plumber_words import PlumberWords
from app.reading.table_reader import read_tables
from app.reading.types import Table

PDF = (
    Path(__file__).resolve().parents[4] / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
)
pytestmark = pytest.mark.skipif(not PDF.is_file(), reason="Tonbo RHP not present")
REVENUE = (
    Decimal("360.08"),
    Decimal("3626.48"),
    Decimal("4690.80"),
    Decimal("4281.89"),
)
OTHER_INCOME = (Decimal("13.16"), Decimal("72.91"), Decimal("53.10"), Decimal("37.07"))
TOTAL_INCOME = (
    Decimal("373.24"),
    Decimal("3699.39"),
    Decimal("4743.90"),
    Decimal("4318.96"),
)


@pytest.fixture(scope="module")
def tables() -> dict[int, list[Table]]:
    out: dict[int, list[Table]] = {}
    with PlumberWords(PDF) as reader:
        for index in (93, 333):
            width, height = reader.page_size(index)
            out[index] = read_tables(
                reader.words(index),
                page_index=index,
                page_width=width,
                page_height=height,
            )
    return out


@pytest.mark.unit
@pytest.mark.parametrize("index", [93, 333])
def test_benchmark_page_has_one_statement_table_with_four_period_columns(
    tables: dict[int, list[Table]], index: int
) -> None:
    assert len(tables[index]) == 1
    table = tables[index][0]
    assert len(table.columns) == 4 and table.unit.scale == Decimal(1_000_000)
    assert table.scope == "restated_consolidated"
    assert [c.period_end.isoformat() for c in table.columns] == [  # type: ignore[union-attr]
        "2026-06-30",
        "2026-03-31",
        "2025-03-31",
        "2024-03-31",
    ]


@pytest.mark.unit
@pytest.mark.parametrize("index", [93, 333])
def test_revenue_row_reproduces_the_pymupdf_baseline(
    tables: dict[int, list[Table]], index: int
) -> None:
    row = tables[index][0].row("Revenue from Operations")

    assert row is not None and row.values == REVENUE and row.pdf_page_index == index


@pytest.mark.unit
@pytest.mark.parametrize("index", [93, 333])
def test_statement_foots_and_has_no_arity_mismatch(
    tables: dict[int, list[Table]], index: int
) -> None:
    """Total income = revenue + other income in every column (independent check of the reading)."""
    table = tables[index][0]

    assert table.row("Other Income").values == OTHER_INCOME  # type: ignore[union-attr]
    assert table.row("Total Income").values == TOTAL_INCOME  # type: ignore[union-attr]
    assert [a + b for a, b in zip(REVENUE, OTHER_INCOME, strict=True)] == list(TOTAL_INCOME)
    assert [f for f in table.flags if f.code == "ROW_ARITY_MISMATCH"] == []
    assert len(table.rows) == {93: 24, 333: 22}[index]  # every value-bearing line of the page


@pytest.mark.unit
@pytest.mark.parametrize("index", [93, 333])
def test_split_digits_and_brackets_are_read_right(
    tables: dict[int, list[Table]], index: int
) -> None:
    table = tables[index][0]

    assert table.row("Changes in Inventories of Finished Goods").values == (  # type: ignore[union-attr]
        Decimal("-610.32"),
        Decimal("119.69"),
        Decimal("-106.98"),
        Decimal("66.55"),
    )
    assert table.row(
        "Restated Profit / (Loss) for the period / year, net of tax"
        if index == 333
        else "Restated Profit for the year, net of Tax"
    ).values == (  # type: ignore[union-attr]
        Decimal("-177.37"),
        Decimal("508.80"),
        Decimal("727.57"),
        Decimal("685.43"),
    )


@pytest.mark.unit
def test_notes_column_and_leading_dashes(tables: dict[int, list[Table]]) -> None:
    assert tables[333][0].row("Revenue from Operations").note_ref == "28"  # type: ignore[union-attr]
    assert tables[333][0].row("Total Income").note_ref is None  # type: ignore[union-attr]
    assert all(not r.label.startswith(("-", "\u2013")) for r in tables[93][0].rows)


@pytest.mark.unit
def test_pdfium_text_has_the_same_revenue_numbers() -> None:
    with PdfFile(PDF) as pdf:
        assert len(pdf) == 554
        for index in (93, 333):
            text = pdf.page_text(index)
            assert all(f"{v:,}" in text for v in REVENUE)
