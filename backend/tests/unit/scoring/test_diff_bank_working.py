"""Scenario diff against a workbook with the same shape (SYNTHETIC numbers)."""

from __future__ import annotations

import importlib.util
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook

pytestmark = pytest.mark.unit
ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location(
    "diff_bank_working", ROOT / "eval/scoring/diff_bank_working.py"
)
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules["diff_bank_working"] = mod
spec.loader.exec_module(mod)


def _sheet(
    rows: list[tuple[object, object, object]],
    heading: str = "If 40 times oversubscription",
) -> Any:
    book = Workbook()
    sheet = book.active
    sheet.title = "IPO working"
    sheet["B1"] = heading
    for i, (a, t, p) in enumerate(rows, start=3):
        sheet.cell(i, 2, a), sheet.cell(i, 3, t), sheet.cell(i, 4, p)
    return sheet


def test_matching_row_is_applied_over_times() -> None:
    rows = mod.scenario_rows(_sheet([(100, 40, 2.5)]))
    assert [(r.status, r.ours) for r in rows] == [("MATCH", Decimal("2.5"))]


def test_a_printed_value_that_disagrees_is_different() -> None:
    assert mod.scenario_rows(_sheet([(100, 40, 3)]))[0].status == "DIFFERENT"


def test_a_row_with_another_multiple_than_its_heading_is_flagged_not_failed() -> None:
    row = mod.scenario_rows(_sheet([(100, 50, 2)]))[0]
    assert row.status == "MATCH" and row.note.startswith("HEADING_DIFFERS")


def test_text_and_zero_rows_are_skipped() -> None:
    assert mod.scenario_rows(_sheet([("Qtm", "Times", "Allot"), (100, 0, 1)])) == []
