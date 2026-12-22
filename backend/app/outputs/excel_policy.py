"""Policy Tests and Limits and Headroom sheets, filled from the stored policy results.

Amounts are in crore and written as numbers. Every row names its policy clause; the readings of a
check that has two are listed side by side, and the sheet gives no view of its own.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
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


# Plain words for the Policy Tests sheet. Threshold-free: the clause column names the source and
# a bank pack can set different limits under the same rule key.
_CHECK_NAMES = {
    "RATING": "Credit rating and outlook meet the minimum",
    "MARKET_CAP": "Market value after the issue meets the minimum",
    "PROFIT": "Profitable in each of the last 3 full years",
    "FREE_FLOAT": "Enough shares trade freely after the issue",
    "BANK_HOLDING": "Bank's holding stays under the limit",
    "GROUP_CONCENTRATION": "Group exposure stays under the limit",
    "STOP_LOSS": "Loss stays within the stop-loss limit (after allotment)",
    "DEFAULTER_LIST": "Company is not on a defaulter list",
    "LEGAL_CASES": "No material legal cases",
    "DEFAULT_LOOKBACK": "No recent loan defaults",
    "RECOGNISED_EXCHANGE": "Listing on a recognised stock exchange",
    "CONFLICT_OF_INTEREST": "No conflict of interest",
    "PROFIT_TECH_VARIANT": "Profit test, technology-company route",
    "LIMIT_ISSUER": "Limit for one issuer",
    "LIMIT_ANNUAL": "Annual IPO investment limit",
    "LIMIT_CME": "Capital-market exposure limit",
    "INTERNAL_LIMIT_SINGLE_ISSUE": "Amount for one issue stays under the limit",
    "INTERNAL_LIMIT_TOTAL_SUBSCRIPTION": "Total subscription stays under the limit",
    "REGULATORY_STATUTORY_SHAREHOLDING": "Bank's shareholding stays within the legal limit",
    "REGULATORY_CME_TOTAL": "All stock-market exposure within the regulatory limit",
    "REGULATORY_CME_DIRECT": "Direct share investments within the regulatory limit",
    "REGULATORY_SINGLE_BORROWER": "Exposure to this company within the regulatory limit",
    "REGULATORY_GROUP_BORROWER": "Exposure to its group within the regulatory limit",
    "SMALL_ISSUER_REVIEWER_ROUTE": "Small issuer: extra reviewer step",
}
_OUTCOMES = {
    "PASS": "Meets the rule",
    "FAIL": "Breaks the rule",
    "CONDITIONAL": "Meets the rule, with a condition to note",
    "MANUAL_REVIEW": "A person must check",
    "NOT_YET_TESTABLE": "Cannot be tested yet",
}
_MEANINGS = {
    "MISSING_INPUT": "A fact this check needs has not been accepted or entered yet.",
    "BANK_POLICY_INPUT_REQUIRED": "The bank's own rule or limit for this check is not set yet.",
    "BANK_FIGURE_REQUIRED": "Needs the bank's own figures, entered by a person.",
    "ATTESTATION_REQUIRED": "A person must read the document and confirm this.",
    "LATEST_INTERIM_LOSS": "The full years are profitable, but the latest part-year shows a loss.",
    "NOT_YET_TESTABLE": "Applies only after allotment, once there is a market price.",
    "CONFLICT_OPEN": "Two pages give different values; a person must choose one first.",
    "STALE_INPUT": "An input has changed since the check ran; run the checks again.",
    "POLICY_CONFLICT": "Two policy sources give different terms; a person must decide.",
}


def check_name(rule_key: str) -> str:
    words = rule_words(rule_key)
    core = "_".join(w.upper() for w in words)
    return (
        _CHECK_NAMES.get(core)
        or _CHECK_NAMES.get(words[-1].upper() if words else "")
        or (rule_label(rule_key))
    )


def _meaning(verdict: str, reason: str) -> str:
    if verdict == "PASS":
        return "Nothing to do."
    if verdict == "FAIL":
        return "A person must review this before any decision."
    code = reason.split(":", 1)[0]
    if code in _MEANINGS:
        return _MEANINGS[code]
    if verdict in _MEANINGS:
        return _MEANINGS[verdict]
    return reason.replace("_", " ").capitalize()


def outcome_text(verdict: str, reason: str) -> str:
    """ "Cannot be tested yet: the bank's own rule ..." in one cell."""
    outcome = _OUTCOMES.get(verdict, verdict.replace("_", " ").capitalize())
    return f"{outcome}. {_meaning(verdict, reason)}"


def _stated_first(rows: Sequence[PolicyRow]) -> list[PolicyRow]:
    """Rules with a stated clause first; rules still waiting for the bank's clause after."""
    return sorted(rows, key=lambda r: r.clause_ref.strip().upper() == "TO_BE_MAPPED")


def _crore(raw: object) -> Decimal:
    return (Decimal(str(raw)) / CRORE).quantize(TWO_DP, ROUND_HALF_UP)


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
    sheet.append(
        ("Rule", "Clause", "Result", "Reason", "Readings", "Check", "Outcome", "What it means")
    )
    for row in _stated_first(rows):
        sheet.append(
            (
                row.rule_key,
                row.clause_ref,
                row.verdict,
                row.reason,
                _reading_text(row.detail),
                check_name(row.rule_key),
                _OUTCOMES.get(row.verdict, row.verdict.replace("_", " ").capitalize()),
                _meaning(row.verdict, row.reason),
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
        sheet.cell(out, 1, check_name(row.rule_key))
        sheet.cell(out, 2, row.clause_ref)
        _put_amounts(sheet, out, row.detail.get("limit") or {}, 3)
        sheet.cell(out, 3 + len(LIMIT_COLUMNS) + 1, outcome_text(row.verdict, row.reason))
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
