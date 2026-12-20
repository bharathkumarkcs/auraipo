"""Label variants for balance-sheet, cash-flow and P&L lines (Task 3 of the generalisation session).

Labels are SYNTHETIC short strings in the printed shapes listed in reports/bench/blind_diagnosis.md.
A variant maps only when it is the same line reworded; an ambiguous line returns NO_MAPPING.
"""

from __future__ import annotations

import pytest
from app.extract.financials import NO_MAPPING, Statement, extract_financials, map_label
from app.reading.table_reader import read_tables
from tests.unit.reading.layout import EDGES, PITCH, row

BS, CF, PNL = Statement.BS, Statement.CF, Statement.PNL


@pytest.mark.unit
@pytest.mark.parametrize(
    ("label", "statement", "key"),
    [
        # enumerators before or after the printed label
        ("(a) Trade receivables", BS, "bs.trade_receivables"),
        ("1 Inventories", BS, "bs.inventories"),
        ("Total Non Current Liabilities (2)", BS, "bs.total_non_current_liabilities"),
        ("I Total Income", PNL, "fin.total_income"),
        ("(i) Current tax", PNL, "fin.current_tax"),
        # wording variants of the same line
        ("Total Shareholder's Funds", BS, "bs.total_equity"),
        ("Total Liabilities and Equity", BS, "bs.total_equity_and_liabilities"),
        ("(iii) Cash and cash equivalents", BS, "fin.cash_equivalents"),
        ("Cash & Cash Equivalent", BS, "fin.cash_equivalents"),
        ("Net cash flow generated from/(used in) operating activities (A)", CF,
         "cf.net_cash_operating"),
        ("Net cash flows generated from operating activities (A)", CF, "cf.net_cash_operating"),
        ("Net cash generated / (used in) from investing activities (B)", CF,
         "cf.net_cash_investing"),
        ("Net cash flows used in investing activities (B)", CF, "cf.net_cash_investing"),
        ("VIII Net Cash from Financing Activities", CF, "cf.net_cash_financing"),
        ("Restated Profit before tax", CF, "cf.profit_before_tax"),
        ("Profit/(loss) before tax", CF, "cf.profit_before_tax"),
        ("Purchase of property, plant and equipment (including CWIP)", CF, "fin.capex"),
        ("Total Tax Expenses", PNL, "fin.tax_expense"),
        ("Cost of material consumed", PNL, "fin.cost_of_materials"),
        ("Employees benefit expenses", PNL, "fin.employee_cost"),
        ("Profit/(loss) before tax", PNL, "fin.pbt"),
        ("Profit/(loss) for the period", PNL, "fin.pat"),
        ("Basic (in INR)", PNL, "fin.eps_basic"),
        ("Diluted (Rs.)", PNL, "fin.eps_diluted"),
        ("Purchase of fixed assets", CF, "fin.capex"),
        ("Depreciation, amortization and impairment", PNL, "fin.depreciation_amortisation"),
        (
            "Borrowings (other than debt securities)",
            BS,
            "fin.borrowings_other_than_debt_securities",
        ),
        ("Loans", BS, "fin.loans"),
        ("Cash and cash equivalents at the end of the year", CF, "fin.cash_end_of_period"),
    ],
)  # fmt: skip
def test_variant_maps_to_its_key(label: str, statement: Statement, key: str) -> None:
    assert map_label(label, statement) == key


@pytest.mark.unit
@pytest.mark.parametrize(
    ("label", "statement"),
    [
        ("Borrowings", BS),  # printed under both current and non-current: ambiguous
        ("Share capital", BS),
        ("Other intangible assets", BS),
        ("Total outstanding dues of micro and small enterprises", BS),
        ("Cash flows from operating activities before taxes", CF),
        ("Basic & Diluted before bonus (INR)", PNL),
    ],
)
def test_ambiguous_or_unknown_label_is_no_mapping(label: str, statement: Statement) -> None:
    assert map_label(label, statement) is None


@pytest.mark.unit
def test_unmapped_rows_carry_the_no_mapping_status() -> None:
    words = []
    for i, (label, values) in enumerate(
        [("Total assets", ["1.00", "2.00", "3.00"]), ("Borrowings", ["4.00", "5.00", "6.00"]),
         ("Total liabilities", ["7.00", "8.00", "9.00"])]  # fmt: skip
    ):
        words += row(100.0 + i * PITCH, label, values, EDGES[1:])
    tables = read_tables(words, page_index=2, page_width=612, page_height=792)

    result = extract_financials(tables)

    assert [(u.label, u.status) for u in result.unmapped] == [("Borrowings", NO_MAPPING)]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("label", "statement", "key"),
    [
        # T4: same line, different wording (SYNTHETIC labels in printed shapes)
        ("(b) Deferred tax (credit)", PNL, "fin.deferred_tax"),
        ("Deferred tax charge/(credit)", PNL, "fin.deferred_tax"),
    ],
)  # fmt: skip
def test_t4_clear_variants_map(label: str, statement: Statement, key: str) -> None:
    assert map_label(label, statement) == key


@pytest.mark.unit
@pytest.mark.parametrize(
    ("label", "statement"),
    [
        ("Deferred tax assets (Net)", BS),  # a balance-sheet line, not the P&L charge
        ("Cash and cash equivalents at the beginning of the year", CF),
    ],
)
def test_t4_unclear_labels_stay_no_mapping(label: str, statement: Statement) -> None:
    assert map_label(label, statement) is None
