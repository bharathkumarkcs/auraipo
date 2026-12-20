"""Synthetic-text unit tests for Task A4: generic Ind AS / Schedule III label variants."""

from __future__ import annotations

import pytest
from app.extract.financials import Statement, extract_financials, map_label
from app.reading.table_reader import read_tables
from tests.unit.reading.layout import EDGES, PITCH, row

BS, PNL = Statement.BS, Statement.PNL


@pytest.mark.unit
@pytest.mark.parametrize(
    ("label", "statement", "expected"),
    [
        ("(e) Others expenses", PNL, "fin.other_expenses"),
        ("Other Comprehensive Income", PNL, "fin.other_comprehensive_income"),
        ("(a) Interest income", PNL, "fin.interest_income"),
        (
            "(b) Impairment on financial instruments",
            PNL,
            "fin.impairment_financial_instruments",
        ),
        ("(f) Investments", BS, "fin.investments"),
        ("(c) Debt securities", BS, "fin.debt_securities"),
        ("(e) Subordinated liabilities", BS, "fin.subordinated_liabilities"),
    ],
)
def test_generic_schedule_iii_variants_map_to_canonical_keys(
    label: str, statement: Statement, expected: str
) -> None:
    assert map_label(label, statement) == expected


@pytest.mark.unit
def test_synthetic_lender_pnl_extracts_interest_impairment_others_and_oci() -> None:
    words = []
    rows = [
        ("Revenue from operations", ["1,000.00", "900.00", "800.00"]),
        ("(a) Interest income", ["750.00", "680.00", "600.00"]),
        ("(b) Impairment on financial instruments", ["40.00", "35.00", "30.00"]),
        ("(e) Others expenses", ["120.00", "110.00", "95.00"]),
        ("Profit before tax", ["500.00", "450.00", "400.00"]),
        ("Other Comprehensive Income", ["(12.50)", "8.00", "4.00"]),
    ]
    for i, (label, values) in enumerate(rows):
        words += row(100.0 + i * PITCH, label, values, EDGES[1:])
    tables = read_tables(words, page_index=0, page_width=612, page_height=792)

    result = extract_financials(tables)
    keys = {c.key for c in result.candidates}

    assert {
        "fin.revenue_from_operations",
        "fin.interest_income",
        "fin.impairment_financial_instruments",
        "fin.other_expenses",
        "fin.pbt",
        "fin.other_comprehensive_income",
    } <= keys
