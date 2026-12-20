"""Allocation by category and application scenarios in the workbook (SYNTHETIC numbers)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.outputs.excel_allocation import SCENARIO_MULTIPLES, fill_allocation_sheet
from openpyxl import Workbook

pytestmark = pytest.mark.unit

FACTS = {
    "issue.qib_shares": Decimal("500000"),
    "issue.nii_shares": Decimal("150000"),
    "issue.retail_shares": Decimal("350000"),
    "issue.price_floor": Decimal("100"),
    "issue.price_cap": Decimal("110"),
}


def _rows(book: Workbook) -> list[tuple[object, ...]]:
    return [tuple(c.value for c in row) for row in book["Allocation"].iter_rows()]


def test_each_category_shows_shares_and_amounts_at_floor_and_cap_in_crore() -> None:
    book = Workbook()
    fill_allocation_sheet(book, FACTS, proposal_amount=None)
    qib = next(r for r in _rows(book) if r[0] == "QIB")
    assert qib[1] == Decimal("500000")
    assert qib[2] == Decimal("5.00")  # 500,000 x 100 / 10,000,000
    assert qib[3] == Decimal("5.50")


def test_categories_that_were_not_read_are_listed_as_not_available() -> None:
    book = Workbook()
    fill_allocation_sheet(book, {"issue.price_cap": Decimal("110")}, proposal_amount=None)
    row = next(r for r in _rows(book) if r[0] == "Retail")
    assert row[1] == "Not available"


def test_scenarios_divide_the_application_by_each_multiple() -> None:
    book = Workbook()
    fill_allocation_sheet(book, FACTS, proposal_amount=Decimal("250000000"))  # 25 crore
    rows = _rows(book)
    header = next(i for i, r in enumerate(rows) if r[0] == "Subscription multiple")
    scenarios = {r[0]: r[1] for r in rows[header + 1 :] if isinstance(r[0], Decimal)}
    assert scenarios[Decimal(10)] == Decimal("2.50")
    assert set(scenarios) == set(SCENARIO_MULTIPLES)


def test_no_scenarios_without_a_proposal_amount() -> None:
    book = Workbook()
    fill_allocation_sheet(book, FACTS, proposal_amount=None)
    assert not any(r[0] == "Subscription multiple" for r in _rows(book))
