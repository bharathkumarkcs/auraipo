"""Policy Tests and Limits and Headroom sheets, filled from the stored policy results.

Amounts are in crore and written as numbers. Every row names its policy clause; the readings of a
check that has two are listed side by side, and the sheet gives no view of its own.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any

from openpyxl import Workbook

from app.api.note_policy_sections import (
    CRORE,
    EXPOSURE_LABELS,
    LIMIT_WORD,
    PROPOSAL_LABELS,
    TWO_DP,
    PolicyRow,
    rule_label,
    rule_words,
)

AMOUNT_FORMAT = "#,##0.00"
LIMIT_COLUMNS = (
    ("limit_amount", "Limit (crore)"),
    ("used", "Used (crore)"),
    ("headroom_before", "Headroom before (crore)"),
    ("proposed", "Proposed (crore)"),
    ("headroom_after", "Headroom after (crore)"),
)


def _crore(raw: object) -> Decimal:
    return (Decimal(str(raw)) / CRORE).quantize(TWO_DP)


def _reading_text(detail: Mapping[str, Any]) -> str:
    alts = detail.get("alternatives") or []
    return "; ".join(f"{alt.get('label', '')}: {alt.get('verdict', '')}" for alt in alts)


def _put_amounts(sheet: Any, row: int, limit: Mapping[str, Any], first_col: int) -> None:
    for offset, (key, _title) in enumerate(LIMIT_COLUMNS):
        if limit.get(key) is not None:
            sheet.cell(row, first_col + offset, _crore(limit[key])).number_format = AMOUNT_FORMAT
    if limit.get("utilisation_pct_after") is not None:
        sheet.cell(
            row,
            first_col + len(LIMIT_COLUMNS),
            Decimal(str(limit["utilisation_pct_after"])),
        )


def _fill_tests(book: Workbook, rows: Sequence[PolicyRow]) -> None:
    if not rows:
        return
    sheet = book["Policy Tests"]
    sheet.append(("Rule", "Clause", "Result", "Reason", "Readings"))
    for row in rows:
        sheet.append(
            (
                row.rule_key,
                row.clause_ref,
                row.verdict,
                row.reason,
                _reading_text(row.detail),
            )
        )


def _fill_limits(book: Workbook, rows: Sequence[PolicyRow], figures: Mapping[str, str]) -> None:
    limit_rows = [r for r in rows if LIMIT_WORD in rule_words(r.rule_key)]
    labels = {**PROPOSAL_LABELS, **EXPOSURE_LABELS}
    shown = [(labels[key], figures[key]) for key in labels if key in figures]
    if not limit_rows and not shown:
        return
    sheet = book["Limits and Headroom"]
    titles = [title for _, title in LIMIT_COLUMNS]
    sheet.append(("Limit", "Clause", *titles, "Utilisation after (%)", "Result"))
    for row in limit_rows:
        out = sheet.max_row + 1
        sheet.cell(out, 1, rule_label(row.rule_key))
        sheet.cell(out, 2, row.clause_ref)
        _put_amounts(sheet, out, row.detail.get("limit") or {}, 3)
        sheet.cell(out, 3 + len(LIMIT_COLUMNS) + 1, f"{row.verdict} {row.reason}".strip())
        for alt in row.detail.get("alternatives") or []:
            if not alt.get("limit"):
                continue
            alt_row = sheet.max_row + 1
            sheet.cell(alt_row, 1, f"  reading: {alt.get('label', '')}")
            _put_amounts(sheet, alt_row, alt["limit"], 3)
            sheet.cell(alt_row, 3 + len(LIMIT_COLUMNS) + 1, str(alt.get("verdict", "")))
    if shown:
        sheet.append(())
        sheet.append(("Bank figures entered by a person (crore)", "Amount"))
        for label, raw in shown:
            sheet.append((label, _crore(raw)))
            sheet.cell(sheet.max_row, 2).number_format = AMOUNT_FORMAT


def fill_policy_sheets(
    book: Workbook, rows: Sequence[PolicyRow], figures: Mapping[str, str]
) -> None:
    """Write the policy result and limit tables into the working's own sheets."""
    _fill_tests(book, rows)
    _fill_limits(book, rows, figures)
