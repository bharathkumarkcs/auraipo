"""How the exception report reads: plain-English details, tidy columns and a PDF table.

The rows and their order come from the caller; this module only words and lays them out.
"""

# no-float-lint: layout-only  (page sizes and font points; no money here)

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from html import escape
from pathlib import Path

from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.outputs.labels import field_label, formula_name, input_name
from app.readiness.gates import ExceptionRecord

TYPE_NAMES = {
    "MISSING": "Missing field",
    "CONFLICTING": "Conflicting values",
    "STALE": "Stale data",
    "UNSUPPORTED": "Unsupported calculation or check",
    "LOW_CONFIDENCE": "Needs a person to check",
    "POLICY_BREACH": "Policy breach",
}
_WHAT = {
    "MANDATORY_FIELD_MISSING": (
        "A required fact has not been accepted.",
        "Accept it in the Evidence map, or mark it not available with a reason.",
    ),
    "STALE_ACCEPTED_INPUT": (
        "An accepted value has been replaced by a newer document.",
        "Check the newer document and accept the fresh value.",
    ),
    "STALE_INPUT": (
        "A calculation used a value that has since changed.",
        "Run the calculations again.",
    ),
    "CALC_BLOCKED": (
        "A calculation could not run.",
        "Supply the missing input, then run the calculations again.",
    ),
    "MISSING_INPUT": (
        "A calculation could not run because an input is missing.",
        "Supply the missing input, then run the calculations again.",
    ),
    "OCR_UNREADABLE": ("A scanned page could not be read.", ""),
    "POLICY_SOURCE_CONFLICT": ("Two policy sources give different terms.", ""),
}
HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
WIDTHS = {"A": 13, "B": 24, "C": 30, "D": 70, "E": 18, "F": 7, "G": 10, "H": 9, "I": 10}


def type_name(category: str) -> str:
    return TYPE_NAMES.get(category, category.replace("_", " ").capitalize())


_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_CALC_REASONS = {
    "UNIT_MISMATCH": "The inputs are in different units, or one has no unit.",
    "NON_COMPARABLE_PERIOD": (
        "The inputs come from different periods (for example a full year and a quarter)."
    ),
    "BASIS_MISMATCH": "The inputs mix standalone and consolidated, or restated and audited.",
    "DENOM_NONPOSITIVE": "The figure it divides by is zero or negative.",
}
_RECALC = "Supply or correct the input, then run the calculations again."


def field_name(raw: str) -> str:
    """A field key or formula id becomes its plain name; text that is already words is kept."""
    if raw.startswith("FM-"):
        return formula_name(raw)
    return field_label(raw) if raw and " " not in raw and "." in raw else raw


_ID_SOURCES = {
    "UNSUPPORTED": "System calculation",
    "CONFLICTING": "Decision on Facts that disagree",
    "POLICY_BREACH": "Policy check",
}


def source_text(ref: str, category: str = "UNSUPPORTED") -> str:
    """Internal row ids mean nothing to a reader: say what kind of record the row comes from."""
    if not _UUID.fullmatch(ref or ""):
        return ref
    return _ID_SOURCES.get(category, "Stored record")


def _calc_detail(code: str) -> str:
    head, _, operand = code.partition(":")
    if head == "MISSING_INPUT" and operand:
        return f"Cannot be calculated yet: it needs {input_name(operand)}. {_RECALC}"
    reason = _CALC_REASONS.get(head)
    return f"Cannot be calculated: {reason[0].lower()}{reason[1:]} {_RECALC}" if reason else ""


def describe(record: ExceptionRecord) -> str:
    """One readable sentence (or two) saying what is wrong and what to do."""
    code = record.code
    if code.startswith("OPEN_CONFLICT"):
        return (
            "Documents print different values for this fact. Open Facts that disagree and "
            "choose one, with a reason."
        )
    if record.category == "UNSUPPORTED" and (detail := _calc_detail(code)):
        return detail
    what, todo = _WHAT.get(code, ("", ""))
    if not what:
        return record.action.strip()
    return f"{what} {todo or record.action}".strip()


def style_sheet(sheet: Worksheet, header_row: int = 3) -> None:
    sheet["A2"].font = Font(bold=True, size=14, color="1F3A5F")
    sheet["A1"].font = Font(size=8, color="808080")
    for cell in sheet[header_row]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEADER_FILL
    for column, width in WIDTHS.items():
        sheet.column_dimensions[column].width = width
    for row in sheet.iter_rows(min_row=header_row + 1):
        for cell in row:
            cell.alignment = Alignment(wrap_text=True, vertical="top")
    sheet.freeze_panes = f"A{header_row + 1}"


def save_pdf(records: Sequence[ExceptionRecord], state_hash: str, path: Path) -> None:
    base = getSampleStyleSheet()
    cell = ParagraphStyle("c", parent=base["BodyText"], fontSize=8, leading=10)
    head = ParagraphStyle("h", parent=cell, textColor=colors.white, fontName="Helvetica-Bold")
    story: list[object] = [
        Paragraph("Exception Report", ParagraphStyle(
            "t", parent=base["Title"], alignment=0, textColor=colors.HexColor("#1F3A5F"))),
        Paragraph(escape(f"Built from state {state_hash}"), ParagraphStyle(
            "s", parent=cell, textColor=colors.HexColor("#808080"))),
        Spacer(1, 6),
    ]  # fmt: skip
    counts = Counter(type_name(r.category) for r in records)
    open_count = sum(1 for r in records if r.status == "OPEN")
    summary = (
        f"{len(records)} items, {open_count} open. "
        + "; ".join(f"{name}: {n}" for name, n in sorted(counts.items()))
        if records
        else "No exceptions: nothing is missing, conflicting, stale or in breach."
    )
    story.extend([Paragraph(escape(summary), base["BodyText"]), Spacer(1, 8)])
    if records:
        rows = [
            [
                Paragraph(t, head)
                for t in ("#", "Type", "Field", "Detail", "Page", "Severity", "Status")
            ]
        ]
        for index, record in enumerate(records, start=1):
            rows.append([Paragraph(escape(str(v)), cell) for v in (
                index, type_name(record.category), field_name(record.field_key),
                describe(record), "" if record.pdf_page_index is None else record.pdf_page_index,
                record.severity.title(), record.status.title(),
            )])  # fmt: skip
        widths = [0.8 * cm, 3.6 * cm, 4.6 * cm, 12.4 * cm, 1.3 * cm, 1.9 * cm, 2.0 * cm]
        table = Table(rows, colWidths=widths, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9D2DE")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F8FB")]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ]))  # fmt: skip
        story.append(table)
    SimpleDocTemplate(
        str(path),
        pagesize=landscape(A4),
        subject=state_hash,
        invariant=1,
        leftMargin=1.5 * cm,
        rightMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    ).build(story)
