"""Policy rows for the IC note in plain words: check, result and the basis it was tested on.

The same wording as the working's Policy Tests sheet. Rules whose clause is stated come first;
rules still waiting for the bank's clause follow. Nothing here sets or changes a verdict.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from app.api.note_policy_sections import LIMIT_WORD, PolicyRow, rule_words
from app.outputs.excel_policy import check_name, outcome_text
from app.outputs.note_sections import is_regulatory_rule

_UNMAPPED = "TO_BE_MAPPED"
_CRORE = Decimal(10_000_000)
_AMOUNTS = (
    ("limit_amount", "Limit"),
    ("used", "used"),
    ("headroom_before", "headroom before"),
    ("proposed", "proposed"),
    ("headroom_after", "headroom after"),
)


def _crore(raw: object) -> str:
    value = (Decimal(str(raw)) / _CRORE).quantize(Decimal("0.01"), ROUND_HALF_UP)
    return f"₹{value:,.2f} crore"


def amounts_text(limit: Mapping[str, Any]) -> str:
    """ "Limit ₹150.00 crore; used ₹100.00 crore; ..." from a stored limit result."""
    parts = [f"{name} {_crore(limit[key])}" for key, name in _AMOUNTS if limit.get(key) is not None]
    if limit.get("utilisation_pct_after") is not None:
        pct = Decimal(str(limit["utilisation_pct_after"])).quantize(Decimal("0.01"), ROUND_HALF_UP)
        parts.append(f"utilisation after {pct}%")
    return "; ".join(parts) + "." if parts else ""


def basis_text(clause_ref: str) -> str:
    clause = clause_ref.strip()
    if clause.upper() == _UNMAPPED:
        return "Bank clause not yet mapped"
    if clause.lower().startswith("problem statement"):
        return "Problem statement (stated in the brief, not the bank's policy extract)"
    return clause


def _group(row: PolicyRow) -> str:
    if is_regulatory_rule(row.rule_key):
        return "regulatory"
    return "limits" if LIMIT_WORD in rule_words(row.rule_key) else "guidelines"


def rule_groups(rows: Sequence[PolicyRow]) -> dict[str, list[tuple[str, str, str]]]:
    out: dict[str, list[tuple[str, str, str]]] = {"guidelines": [], "limits": [], "regulatory": []}
    ordered = sorted(rows, key=lambda r: r.clause_ref.strip().upper() == _UNMAPPED)
    for row in ordered:
        result = outcome_text(row.verdict, row.reason)
        amounts = amounts_text(row.detail.get("limit") or {})
        out[_group(row)].append(
            (check_name(row.rule_key), f"{result} {amounts}".strip(), basis_text(row.clause_ref))
        )
    return out


_COUNT_WORDS = (
    ("PASS", "meet the rule"),
    ("CONDITIONAL", "meet it with a condition"),
    ("FAIL", "break it"),
    ("MANUAL_REVIEW", "need a person to check"),
    ("NOT_YET_TESTABLE", "cannot be tested yet"),
)


def compliance_counts(rows: Sequence[PolicyRow]) -> str:
    """ "Of 24 checks: 2 meet the rule, 1 meet it with a condition, ..." (counts only)."""
    if not rows:
        return ""
    counts = {verdict: sum(1 for r in rows if r.verdict == verdict) for verdict, _ in _COUNT_WORDS}
    parts = [f"{counts[v]} {words}" for v, words in _COUNT_WORDS if counts[v]]
    return f"Of {len(rows)} checks: {', '.join(parts)}."
