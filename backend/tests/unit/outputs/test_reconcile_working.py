from __future__ import annotations

import json
import sys
from importlib import import_module
from pathlib import Path

from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

reconcile = import_module("eval.scoring.reconcile_working").reconcile


def _book(path: Path, values: dict[str, object], *, extra: bool = False) -> None:
    book = Workbook()
    sheet = book.active
    sheet.title = "Mapped"
    for address, value in values.items():
        sheet[address] = value
    if extra:
        private = book.create_sheet("Unmapped notes")
        private["A1"] = "must never be read"
    book.save(path)


def test_reconciliation_reports_match_difference_and_missing_sheet(
    tmp_path: Path,
) -> None:
    ours, reference, mapping = (
        tmp_path / "ours.xlsx",
        tmp_path / "ref.xlsx",
        tmp_path / "map.json",
    )
    _book(ours, {"A1": 10, "A2": 7, "A3": 0}, extra=True)
    _book(reference, {"A1": 10, "A2": 5}, extra=True)
    mapping.write_text(
        json.dumps(
            [
                {
                    "metric": "equal",
                    "our_sheet": "Mapped",
                    "our_cell": "A1",
                    "reference_sheet": "Mapped",
                    "reference_cell": "A1",
                },
                {
                    "metric": "different",
                    "our_sheet": "Mapped",
                    "our_cell": "A2",
                    "reference_sheet": "Mapped",
                    "reference_cell": "A2",
                },
                {
                    "metric": "missing",
                    "our_sheet": "Mapped",
                    "our_cell": "A1",
                    "reference_sheet": "Absent",
                    "reference_cell": "A1",
                },
                {
                    "metric": "missing-zero",
                    "our_sheet": "Mapped",
                    "our_cell": "A3",
                    "reference_sheet": "Absent",
                    "reference_cell": "A1",
                },
            ]
        ),
        encoding="utf-8",
    )

    rows = reconcile(ours, reference, mapping)

    assert [(row.metric, row.status) for row in rows] == [
        ("equal", "MATCH"),
        ("different", "DIFFERENT"),
        ("missing", "NOT_MAPPED"),
        ("missing-zero", "NOT_MAPPED"),
    ]
    assert rows[1].difference == "2"
    assert rows[3].our_value == "0"
