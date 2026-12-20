"""Build explicitly synthetic sample artifacts alongside unverified Tonbo candidates."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.outputs.excel import MetricSpec, SourceInput, build_workbook, save_workbook
from app.outputs.factory import (
    AuditRecord,
    build_audit_pack,
    build_exception_report,
    save_audit_pack,
)
from app.outputs.note import Claim, build_note, load_template, save_docx
from app.readiness.gates import ExceptionRecord

OUT = ROOT / "reports" / "sample_outputs"
STAMP = "SYNTHETIC POLICY AND EXPOSURE, NOT THE BANK'S NUMBERS"
FILE_STAMP = "synthetic_policy_and_exposure_not_the_banks_numbers"


def build_samples() -> tuple[Path, ...]:
    candidates = json.loads(
        (ROOT / "reports/bench/predictions_tonbo.json").read_text(encoding="utf-8")
    )
    found = sum(
        item.get("status") == "FOUND"
        for item in candidates.get("predictions", {}).values()
    )
    candidate_text = (
        f"Public Tonbo candidate file contains {found} entries tagged FOUND. "
        "Candidate values are unverified and are not treated as accepted facts."
    )
    OUT.mkdir(parents=True, exist_ok=True)
    stem = f"{FILE_STAMP}_tonbo_candidates"

    sources = (
        SourceInput(
            "post_issue_shares",
            Decimal(1000000),
            "SYNTHETIC_POLICY_AND_EXPOSURE",
            0,
            "SYNTHETIC",
            "A1",
        ),
        SourceInput(
            "price", Decimal(20), "SYNTHETIC_POLICY_AND_EXPOSURE", 0, "SYNTHETIC", "A2"
        ),
    )
    working = build_workbook(
        sources,
        (
            MetricSpec(
                "synthetic_market_cap",
                "FM-16",
                {"post_issue_shares": "post_issue_shares", "price": "price"},
                "Summary",
            ),
        ),
    )
    working.workbook["Summary"]["A1"] = STAMP
    working_path = OUT / f"{stem}_ipo_working.xlsx"
    save_workbook(working, working_path)

    template = load_template(ROOT / "templates/ic_note_mainboard.yaml")
    claim = Claim(
        "executive_summary",
        candidate_text,
        "AI NARRATIVE",
        "reports/bench/predictions_tonbo.json",
        0,
        "candidate file",
        "synthetic-candidate-review",
    )
    note = build_note(template, {"executive_summary": claim}, draft_watermark=STAMP)
    note_path = OUT / f"{stem}_ic_note.docx"
    save_docx(note, note_path)

    exceptions = (
        ExceptionRecord(
            "LOW_CONFIDENCE",
            "tonbo-candidate-set",
            "CANDIDATE_UNVERIFIED",
            "public_candidate_values",
            None,
            "Verify against the public offer document before acceptance",
            "reviewer",
            "MEDIUM",
        ),
    )
    exception_report = build_exception_report(exceptions, "synthetic-state")
    exception_report.workbook["Exceptions"]["B1"] = STAMP
    exception_path = OUT / f"{stem}_exception_report.xlsx"
    exception_report.workbook.save(exception_path)

    audit = build_audit_pack(
        (
            AuditRecord(
                "Audit Event",
                "synthetic-review-change",
                {
                    "source_file": "SYNTHETIC_POLICY_AND_EXPOSURE",
                    "page_or_section": "synthetic field",
                    "before_json": {"value": "SYNTHETIC 10"},
                    "after_json": {"value": "SYNTHETIC 12"},
                    "reviewer": "synthetic-reviewer",
                    "reason": "Corrected a synthetic sample value",
                    "timestamp": "SYNTHETIC",
                    "version": 2,
                },
            ),
        ),
        "synthetic-state",
    )
    audit.workbook["Audit Export"]["J1"] = STAMP
    audit_xlsx = OUT / f"{stem}_audit_trail.xlsx"
    audit_json = ROOT / ".cache" / "sample_output" / f"{stem}_audit_trail.json"
    save_audit_pack(audit, audit_xlsx, audit_json)
    # Stamp the data export too; it is part of the audit-trail deliverable.
    data = json.loads(audit_json.read_text(encoding="utf-8"))
    data["stamp"] = STAMP
    audit_json.write_text(
        json.dumps(data, sort_keys=True, ensure_ascii=False), encoding="utf-8"
    )
    return working_path, note_path, exception_path, audit_xlsx


def main() -> None:
    for path in build_samples():
        book = load_workbook(path) if path.suffix == ".xlsx" else None
        if book is not None:
            book.close()
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
