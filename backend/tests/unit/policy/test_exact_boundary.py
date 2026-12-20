"""Exact-boundary demo (SYNTHETIC share counts): the verdict follows the exact value."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

import pytest
from app.policy.engine import Input, Rule, evaluate_rule

pytestmark = pytest.mark.unit
POST_ISSUE_SHARES = Decimal(1_000_000_000)  # SYNTHETIC
LIMIT_PCT = Decimal(25)  # SYNTHETIC limit: holding at most 25% of post-issue shares
LIMIT_SHARES = POST_ISSUE_SHARES * LIMIT_PCT / 100  # 250,000,000 exactly


def _verdict(shares: Decimal) -> tuple[str, Decimal]:
    percent = shares * 100 / POST_ISSUE_SHARES  # exact: no rounding before the comparison
    rule = Rule(
        "SYN.HOLDING",
        "SYNTHETIC limit",
        input="derived.holding_pct",
        operator="LTE",
        threshold=LIMIT_PCT,
    )
    result = evaluate_rule(
        rule,
        {"derived.holding_pct": Input(percent, "e1")},
        pack_status="APPROVED",
        pack_version="synthetic",
    )
    return result.verdict, percent


def _printed(percent: Decimal) -> str:
    return f"{percent.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}%"


def test_one_share_below_passes_one_share_above_fails_and_both_print_25_percent() -> None:
    below_verdict, below = _verdict(LIMIT_SHARES - 1)
    at_verdict, at = _verdict(LIMIT_SHARES)
    above_verdict, above = _verdict(LIMIT_SHARES + 1)
    assert (below_verdict, at_verdict, above_verdict) == ("PASS", "PASS", "FAIL")
    assert _printed(below) == _printed(at) == _printed(above) == "25.00%"
    assert below < LIMIT_PCT < above
