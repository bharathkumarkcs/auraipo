"""Synthetic tests for Task A6: unit, period and basis never guessed or mixed (D8)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.extract.financials import extract_financials
from app.reading.table_reader import read_tables
from app.reading.types import PeriodKind, Table, Word
from app.reading.units import UNIT_UNKNOWN, detect_unit
from tests.unit.reading.layout import CW, EDGES, PITCH, label_words, row, w

THREE_EDGES = EDGES[1:4]


TWO_EDGES = (380.0, 560.0)


def _two_col_table(
    *,
    page_index: int,
    heading: str | None,
    unit_line: str | None,
    col_headers: tuple[tuple[str, str], tuple[str, str]] = (
        ("Period ended", "June 30, 2026"),
        ("Year ended", "March 31, 2026"),
    ),
) -> list[Table]:
    words: list[Word] = []
    top = 60.0
    if heading:
        words += label_words(heading, top)
        top += PITCH
    if unit_line:
        words += label_words(unit_line, top)
        top += PITCH
    edges = TWO_EDGES
    for (line1, line2), edge in zip(col_headers, edges, strict=True):
        words += label_words(line1, top, x0=edge - CW * len(line1))
        words += label_words(line2, top + PITCH, x0=edge - CW * len(line2))
    body_top = top + 3 * PITCH
    for idx, (label, vals) in enumerate(
        [
            ("Revenue from operations", ["120.00", "480.00"]),
            ("Profit before tax", ["30.00", "110.00"]),
            ("Profit for the year", ["22.00", "82.00"]),
        ]
    ):
        words += row(body_top + idx * PITCH, label, vals, edges)
    return read_tables(words, page_index=page_index, page_width=612, page_height=792)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("unit_text", "expected_scale", "expected_unit"),
    [
        ("(in INR million)", 1_000_000, "INR million"),
        ("(in lakh)", 100_000, "INR lakh"),
        ("(in crore)", 10_000_000, "INR crore"),
        ("(in thousand)", 1_000, "INR thousand"),
    ],
)
def test_unit_statements_scale_and_candidate_unit(
    unit_text: str, expected_scale: int, expected_unit: str
) -> None:
    info = detect_unit([unit_text])
    assert info.scale == Decimal(expected_scale)

    tables = _two_col_table(
        page_index=0,
        heading="Consolidated Statement of Profit and Loss",
        unit_line=unit_text,
    )
    cands = extract_financials(tables).candidates
    assert cands
    assert all(c.unit_scale == expected_scale and c.unit == expected_unit for c in cands)


@pytest.mark.unit
def test_mid_document_unit_switch_and_quarter_next_to_year_stay_distinct() -> None:
    million_tbl = _two_col_table(
        page_index=5,
        heading="Restated Consolidated Statement of Profit and Loss",
        unit_line="(in INR million)",
        col_headers=(
            ("Three months ended", "June 30, 2026"),
            ("Year ended", "March 31, 2026"),
        ),
    )
    lakh_tbl = _two_col_table(
        page_index=12,
        heading="Restated Consolidated Statement of Profit and Loss",
        unit_line="(in lakh)",
        col_headers=(
            ("Three months ended", "June 30, 2026"),
            ("Year ended", "March 31, 2026"),
        ),
    )

    cands = extract_financials([*million_tbl, *lakh_tbl]).candidates
    rev_p5 = {
        c.period_end: c
        for c in cands
        if c.page_index == 5 and c.key == "fin.revenue_from_operations"
    }
    rev_p12 = {
        c.period_end: c
        for c in cands
        if c.page_index == 12 and c.key == "fin.revenue_from_operations"
    }

    assert rev_p5[date(2026, 6, 30)].period_kind == PeriodKind.STUB
    assert rev_p5[date(2026, 6, 30)].period == "2026-06-30 (STUB)"
    assert rev_p5[date(2026, 3, 31)].period_kind == PeriodKind.FULL_YEAR
    assert rev_p5[date(2026, 3, 31)].period == "2026-03-31 (FULL_YEAR)"
    assert rev_p5[date(2026, 6, 30)].unit_scale == 1_000_000
    assert rev_p12[date(2026, 6, 30)].unit_scale == 100_000
    assert rev_p12[date(2026, 6, 30)].unit == "INR lakh"


@pytest.mark.unit
def test_standalone_and_consolidated_headings_never_mix_even_when_unit_omitted() -> None:
    consolidated = _two_col_table(
        page_index=10,
        heading="Restated Consolidated Statement of Profit and Loss",
        unit_line="(in INR million)",
    )
    standalone_no_unit = _two_col_table(
        page_index=11,
        heading="Restated Standalone Statement of Profit and Loss",
        unit_line=None,
    )

    cands = extract_financials([*consolidated, *standalone_no_unit]).candidates
    cons_cands = [c for c in cands if c.page_index == 10]
    stand_cands = [c for c in cands if c.page_index == 11]

    assert all(c.basis == "Restated Consolidated" and c.unit == "INR million" for c in cons_cands)
    assert all(c.basis == "Restated Standalone" for c in stand_cands)
    # Standalone table omitted unit; it must stay unresolved, never inherited from Consolidated.
    assert all(c.unit_scale is None and c.unit == "" for c in stand_cands)
    assert all(UNIT_UNKNOWN in {f.code for f in c.flags} for c in stand_cands)


@pytest.mark.unit
def test_missing_unit_period_basis_stay_unresolved_across_distant_tables() -> None:
    earlier = _two_col_table(
        page_index=5,
        heading="Consolidated Statement of Profit and Loss",
        unit_line="(in INR crore)",
    )
    words = []
    edges = TWO_EDGES
    for header, edge in zip(("Col A", "Col B"), edges, strict=True):
        words += [w(header, edge, 100.0)]
    for idx, (label, vals) in enumerate(
        [
            ("Revenue from operations", ["10.00", "20.00"]),
            ("Profit before tax", ["2.00", "4.00"]),
            ("Profit for the year", ["1.50", "3.00"]),
        ]
    ):
        words += row(100.0 + (idx + 2) * PITCH, label, vals, edges)
    unresolved_tbl = read_tables(words, page_index=40, page_width=612, page_height=792)

    cands = extract_financials([*earlier, *unresolved_tbl]).candidates
    p40 = [c for c in cands if c.page_index == 40]
    assert p40
    for cand in p40:
        assert cand.unit == "" and cand.unit_scale is None
        assert cand.period == "" and cand.period_end is None
        assert cand.basis == "" and cand.scope is None
        codes = {f.code for f in cand.flags}
        assert {"UNIT_UNKNOWN", "PERIOD_UNKNOWN", "BASIS_UNKNOWN"} <= codes
