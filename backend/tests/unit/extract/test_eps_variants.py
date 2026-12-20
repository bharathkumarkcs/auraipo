"""EPS label variants (Lane 1, step 1). SYNTHETIC labels in the shapes SEBI lets filings print.

A merged "Basic and Diluted" row yields both figures; note letters such as "(E = A/C)" are not
part of the name; a combined row on a pre-bonus basis stays unmapped.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.extract.financials import (
    Statement,
    extract_financials,
    map_label,
    map_labels,
)
from app.reading.table_reader import read_tables
from tests.unit.reading.layout import EDGES, PITCH, row

PNL, SUMMARY = Statement.PNL, Statement.SUMMARY
BASIC, DILUTED = "fin.eps_basic", "fin.eps_diluted"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("label", "statement", "keys"),
    [
        ("Basic and Diluted", PNL, [BASIC, DILUTED]),
        ("Basic / Diluted (in INR)", PNL, [BASIC, DILUTED]),
        ("Basic and diluted earnings per share", PNL, [BASIC, DILUTED]),
        ("Earnings per equity share - Basic and Diluted (Rs.)", PNL, [BASIC, DILUTED]),
        ("Diluted (E = A/C)", PNL, [DILUTED]),
        ("Diluted earnings per share (D=A/C) (Rs.)", PNL, [DILUTED]),
        ("Basic (D = A/B)", PNL, [BASIC]),
        ("Diluted EPS (in INR)", PNL, [DILUTED]),
        ("EPS - Diluted", PNL, [DILUTED]),
        ("Earnings/(loss) per share - Diluted", PNL, [DILUTED]),
        ("Restated diluted earnings per equity share", PNL, [DILUTED]),
        ("Diluted EPS (INR)", SUMMARY, [DILUTED]),
        ("Basic EPS (INR)", SUMMARY, [BASIC]),
        ("Revenue from operations", PNL, ["fin.revenue_from_operations"]),
    ],
)
def test_eps_label_variants_map(label: str, statement: Statement, keys: list[str]) -> None:
    assert map_labels(label, statement) == keys


@pytest.mark.unit
def test_single_key_map_label_is_unchanged_for_a_merged_row() -> None:
    assert map_label("Basic and Diluted", PNL) == DILUTED


@pytest.mark.unit
@pytest.mark.parametrize(
    "label",
    ["Basic & Diluted before bonus (INR)", "Weighted average number of shares diluted"],
)
def test_pre_bonus_or_share_count_is_not_eps(label: str) -> None:
    assert map_labels(label, PNL) == []


@pytest.mark.unit
def test_merged_row_gives_both_values_on_one_page_with_one_cell() -> None:
    words = []
    for i, (label, values) in enumerate(
        [("Total income", ["1.00", "2.00", "3.00"]),
         ("Total expenses", ["1.50", "2.50", "3.50"]),
         ("Basic and Diluted (E = A/C)", ["4.25", "3.10", "2.05"])]  # fmt: skip
    ):
        words += row(100.0 + i * PITCH, label, values, EDGES[1:])
    tables = read_tables(words, page_index=7, page_width=612, page_height=792)

    result = extract_financials(tables)

    by_key = {
        k: sorted(
            (c.value, c.page_index) for c in result.candidates if c.key == k and c.value is not None
        )
        for k in (BASIC, DILUTED)
    }
    assert by_key[BASIC] == by_key[DILUTED]
    assert {v for v, _ in by_key[DILUTED]} == {
        Decimal("4.25"),
        Decimal("3.10"),
        Decimal("2.05"),
    }
    assert {p for _, p in by_key[DILUTED]} == {7}


def _read(rows_in: list[tuple[str, list[str]]]):
    words = []
    for i, (label, values) in enumerate(rows_in):
        words += row(100.0 + i * PITCH, label, values, EDGES[1:])
    return read_tables(words, page_index=3, page_width=612, page_height=792)


@pytest.mark.unit
def test_per_share_block_without_a_heading_is_read_as_a_summary_table() -> None:
    tables = _read(
        [("Basic EPS (INR)", ["4.25", "3.10", "2.05"]),
         ("Diluted EPS (INR)", ["4.20", "3.05", "2.00"]),
         ("Net worth", ["9.00", "8.00", "7.00"])]  # fmt: skip
    )

    result = extract_financials(tables)

    diluted = {c.value for c in result.candidates if c.key == DILUTED}
    assert diluted == {Decimal("4.20"), Decimal("3.05"), Decimal("2.00")}
    assert {c.statement for c in result.candidates if c.key == DILUTED} == {SUMMARY}
