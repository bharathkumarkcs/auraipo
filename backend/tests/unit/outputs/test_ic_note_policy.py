"""IC note policy rows: plain check names, stated rules first, limit amounts kept. SYNTHETIC."""

from __future__ import annotations

from app.api.note_policy_sections import PolicyRow
from app.outputs.ic_note_policy import basis_text, rule_groups

CRORE = 10_000_000


def _row(key: str, clause: str, verdict: str, reason: str, detail: dict | None = None) -> PolicyRow:
    return PolicyRow(key, clause, verdict, reason, detail or {})


def test_stated_rules_come_first_with_plain_words() -> None:
    groups = rule_groups(
        [
            _row("IPO.DEFAULTER_LIST.001", "TO_BE_MAPPED", "NOT_YET_TESTABLE",
                 "BANK_POLICY_INPUT_REQUIRED"),
            _row("IPO.MARKET_CAP.001", "Problem statement, compliance scope", "PASS", "OK"),
        ]
    )  # fmt: skip
    first, second = groups["guidelines"]
    assert first[0] == "Market value after the issue meets the minimum"
    assert first[1].startswith("Meets the rule")
    assert second[2] == "Bank clause not yet mapped"


def test_limit_rows_keep_their_amounts() -> None:
    limit = {"limit_amount": str(150 * CRORE), "used": str(100 * CRORE)}
    groups = rule_groups(
        [_row("SYNTHETIC.LIMIT.ISSUER.001", "SYNTHETIC p.9", "PASS", "OK", {"limit": limit})]
    )
    (row,) = groups["limits"]
    assert "Limit ₹150.00 crore; used ₹100.00 crore." in row[1]
    assert basis_text("SYNTHETIC p.9") == "SYNTHETIC p.9"


def test_compliance_counts_sum_the_verdicts() -> None:
    from app.outputs.ic_note_policy import compliance_counts

    rows = [
        _row("IPO.RATING.001", "x", "PASS", "OK"),
        _row("IPO.MARKET_CAP.001", "x", "PASS", "OK"),
        _row("IPO.FREE_FLOAT.001", "x", "MANUAL_REVIEW", "MISSING_INPUT"),
    ]
    assert compliance_counts(rows) == "Of 3 checks: 2 meet the rule, 1 need a person to check."
    assert compliance_counts([]) == ""
