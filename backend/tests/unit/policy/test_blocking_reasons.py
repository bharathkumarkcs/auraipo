"""Every reason the policy engine refuses an automated pass or fail (SYNTHETIC values only)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.policy.engine import (
    Alternative,
    Input,
    Limit,
    Rule,
    evaluate_rule,
)

pytestmark = pytest.mark.unit

GTE = Rule("r.gte", "TO_BE_MAPPED", input="x", operator="GTE", threshold=Decimal("10"))
OK = {"x": Input(Decimal("12"), "SYNTHETIC.e1")}
KW = {"pack_status": "APPROVED", "pack_version": "SYNTHETIC-1"}


def run(
    rule: Rule = GTE, inputs: dict[str, Input] | None = None, **over: object
) -> tuple[str, str | None]:
    result = evaluate_rule(rule, OK if inputs is None else inputs, **{**KW, **over})  # type: ignore[arg-type]
    return result.verdict, result.reason


def test_the_clean_case_passes_so_each_block_below_is_the_cause() -> None:
    assert run() == ("PASS", None)


def test_blocked_when_bank_inputs_are_pending() -> None:
    assert run(bank_inputs_pending=True) == (
        "NOT_YET_TESTABLE",
        "BANK_POLICY_INPUT_REQUIRED",
    )


def test_blocked_when_the_pack_is_not_approved() -> None:
    assert run(pack_status="DRAFT") == ("MANUAL_REVIEW", "POLICY_NOT_APPROVED")


def test_blocked_when_the_pack_has_no_version() -> None:
    assert run(pack_version="") == ("MANUAL_REVIEW", "POLICY_NOT_APPROVED")


def test_blocked_when_the_board_does_not_match() -> None:
    assert run(board_matches=False) == ("MANUAL_REVIEW", "BOARD_MISMATCH")


def test_blocked_when_the_input_is_missing() -> None:
    assert run(inputs={}) == ("MANUAL_REVIEW", "MISSING_INPUT")


def test_blocked_when_the_input_has_no_value() -> None:
    assert run(inputs={"x": Input(None, "SYNTHETIC.e1")}) == (
        "MANUAL_REVIEW",
        "MISSING_INPUT",
    )


@pytest.mark.parametrize("state", ["CONFLICTED", "PROPOSED", "NOT_AVAILABLE"])
def test_blocked_when_the_input_is_not_accepted(state: str) -> None:
    assert run(inputs={"x": Input(Decimal("12"), "SYNTHETIC.e1", state=state)}) == (
        "MANUAL_REVIEW",
        state,
    )


def test_blocked_when_the_input_is_stale() -> None:
    stale = Rule(
        "r.stale",
        "TO_BE_MAPPED",
        input="x",
        operator="GTE",
        threshold=Decimal("10"),
        stale_after_days=30,
    )
    old = {"x": Input(Decimal("12"), "SYNTHETIC.e1", as_on_date=date(2026, 1, 1))}
    assert run(stale, old, as_of=date(2026, 6, 1)) == ("MANUAL_REVIEW", "STALE_INPUT")
    fresh = {"x": Input(Decimal("12"), "SYNTHETIC.e1", as_on_date=date(2026, 5, 20))}
    assert run(stale, fresh, as_of=date(2026, 6, 1)) == ("PASS", None)


def test_blocked_when_the_bank_figure_is_missing() -> None:
    rule = Rule(
        "r.bank",
        "TO_BE_MAPPED",
        input="bank.cap",
        operator="LTE",
        threshold=Decimal("5"),
    )
    assert run(rule, {}, pack_status="BANK_EXTRACT") == (
        "NOT_YET_TESTABLE",
        "BANK_FIGURE_REQUIRED",
    )


def test_blocked_until_allotment_for_a_post_allotment_rule() -> None:
    rule = Rule(
        "r.post",
        "TO_BE_MAPPED",
        input="x",
        operator="GTE",
        threshold=Decimal("1"),
        phase="POST_ALLOTMENT",
    )
    assert run(rule)[0] == "NOT_YET_TESTABLE"
    assert run(rule, has_allotment=True) == ("PASS", None)


def test_blocked_when_an_attestation_is_not_confirmed_with_a_note() -> None:
    rule = Rule("r.att", "TO_BE_MAPPED", input="x", attestation=True)
    assert run(rule, {}) == ("MANUAL_REVIEW", "ATTESTATION_REQUIRED")
    bare = {"x": Input("CONFIRMED", "SYNTHETIC.e1")}
    assert run(rule, bare) == ("MANUAL_REVIEW", "ATTESTATION_REQUIRED")
    noted = {"x": Input("CONFIRMED", "SYNTHETIC.e1", note="checked against the filing")}
    assert run(rule, noted) == ("PASS", None)


def test_blocked_when_a_rule_has_nothing_to_test() -> None:
    rule = Rule("r.empty", "TO_BE_MAPPED", input="x")
    assert run(rule) == ("MANUAL_REVIEW", "MISSING_CHECK")


def test_blocked_when_the_pack_disagrees_with_itself() -> None:
    low = Rule("r.low", "TO_BE_MAPPED", input="x", operator="GTE", threshold=Decimal("10"))
    high = Rule("r.high", "TO_BE_MAPPED", input="x", operator="GTE", threshold=Decimal("20"))
    rule = Rule(
        "r.alt",
        "TO_BE_MAPPED",
        alternatives=(Alternative("a", low), Alternative("b", high)),
    )
    assert run(rule) == ("MANUAL_REVIEW", "POLICY_CONFLICT")


def test_a_limit_shows_used_proposed_and_headroom_and_fails_when_over() -> None:
    limit = Limit(used=("used",), base="base", pct=Decimal("10"), proposed="prop")
    rule = Rule("r.limit", "TO_BE_MAPPED", limit=limit)
    inputs = {
        "base": Input(Decimal("1000"), "SYNTHETIC.b"),
        "used": Input(Decimal("60"), "SYNTHETIC.u"),
        "prop": Input(Decimal("30"), "SYNTHETIC.p"),
    }
    result = evaluate_rule(rule, inputs, **KW)  # type: ignore[arg-type]
    assert result.verdict == "PASS"
    assert result.limit is not None and result.limit["headroom_after"] == Decimal("10")
    inputs["prop"] = Input(Decimal("50"), "SYNTHETIC.p")
    over = evaluate_rule(rule, inputs, **KW)  # type: ignore[arg-type]
    assert over.verdict == "FAIL" and over.limit is not None
    assert over.limit["headroom_after"] == Decimal("-10")
    assert evaluate_rule(rule, {}, **KW).reason == "MISSING_INPUT"  # type: ignore[arg-type]
