from __future__ import annotations

import csv
from pathlib import Path

from app.outputs.factory import (
    AuditRecord,
    build_audit_pack,
    build_exception_report,
    save_audit_csv,
    save_exception_report,
)
from app.readiness.gates import ExceptionRecord
from openpyxl import load_workbook


def test_exception_report_and_audit_export_keep_change_history(tmp_path: Path) -> None:
    categories = (
        "MISSING",
        "CONFLICTING",
        "STALE",
        "UNSUPPORTED",
        "LOW_CONFIDENCE",
        "POLICY_BREACH",
    )
    exceptions = tuple(
        ExceptionRecord(
            category,
            f"source-{index}",
            f"CODE-{index}",
            f"field.{index}",
            index,
            "review this item",
            "reviewer",
            "HIGH",
        )
        for index, category in enumerate(categories)
    )
    report = build_exception_report(exceptions, "synthetic-state")
    exception_xlsx, exception_pdf = (
        tmp_path / "exceptions.xlsx",
        tmp_path / "exceptions.pdf",
    )
    save_exception_report(report, exception_xlsx, exception_pdf)
    exception_sheet = load_workbook(exception_xlsx, data_only=True)["Exceptions"]
    assert {exception_sheet.cell(row, 2).value for row in range(4, 10)} == set(categories)
    assert tuple(exception_sheet.cell(3, col).value for col in range(1, 10)) == (
        "ID",
        "Type",
        "Field",
        "Detail",
        "Source",
        "Page",
        "Severity",
        "Owner",
        "Status",
    )
    assert exception_pdf.read_bytes().startswith(b"%PDF")

    change = AuditRecord(
        "Audit Event",
        "synthetic-change",
        {
            "source_file": "SYNTHETIC.pdf",
            "page_or_section": "Synthetic page 1",
            "before_json": {"value": "10"},
            "after_json": {"value": "12"},
            "actor_id": "synthetic-reviewer",
            "reason": "Corrected synthetic extraction",
            "occurred_at": "synthetic-time",
            "version": 2,
        },
    )
    pack = build_audit_pack((change,), "synthetic-state")
    csv_path = tmp_path / "audit.csv"
    save_audit_csv(pack, csv_path)
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8", newline="")))
    assert rows[0]["original_value"] == "10" and rows[0]["revised_value"] == "12"
    assert rows[0]["reason"] == "Corrected synthetic extraction"
    audit_sheet = pack.workbook["Audit Export"]
    assert audit_sheet.cell(2, 3).value == "10" and audit_sheet.cell(2, 4).value == "12"
