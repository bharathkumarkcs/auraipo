"""Hand-written synthetic policy expectations from Annex C."""

from datetime import date
from decimal import Decimal

import pytest
from app.policy.engine import (
    Input,
    Rule,
    categorical_flip,
    evaluate_pack,
    evaluate_rule,
    load_pack,
    maximum_permissible,
    what_would_flip,
)


@pytest.mark.parametrize(
    ("case_id", "operator", "actual", "threshold", "expected"),
    [
        ("T-POL-01", "GTE", "200", "200", "PASS"),
        ("T-POL-02", "GTE", "199", "200", "FAIL"),
        ("T-POL-03", "GT", "200", "200", "FAIL"),
        ("T-POL-04", "GT", "201", "200", "PASS"),
        ("T-POL-05", "LTE", "200", "200", "PASS"),
        ("T-POL-06", "LTE", "201", "200", "FAIL"),
        ("T-POL-07", "LT", "200", "200", "FAIL"),
        ("T-POL-08", "LT", "199", "200", "PASS"),
        ("T-POL-09", "EQ", "200", "200", "PASS"),
        ("T-POL-10", "NE", "200", "200", "FAIL"),
    ],
)
def test_numeric_operator(
    case_id: str, operator: str, actual: str, threshold: str, expected: str
) -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "metric", operator, threshold)
    result = evaluate_rule(
        rule,
        {"metric": Input(Decimal(actual), "evidence")},
        pack_status="APPROVED",
        pack_version="synthetic-1",
    )
    assert result.verdict == expected, case_id


def test_draft_pack_needs_review() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "metric", "GTE", "0")
    result = evaluate_rule(
        rule,
        {"metric": Input(Decimal(1), "evidence")},
        pack_status="DRAFT",
        pack_version="synthetic-1",
    )
    assert (result.verdict, result.reason) == ("MANUAL_REVIEW", "POLICY_NOT_APPROVED")


def test_missing_input_needs_review() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "metric", "GTE", "0")
    result = evaluate_rule(rule, {}, pack_status="APPROVED", pack_version="synthetic-1")
    assert (result.verdict, result.reason) == ("MANUAL_REVIEW", "MISSING_INPUT")


def test_stale_input_needs_review() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "metric", "GTE", "0", stale_after_days=7)
    result = evaluate_rule(
        rule,
        {"metric": Input(Decimal(1), "evidence", as_on_date=date(2026, 1, 1))},
        pack_status="APPROVED",
        pack_version="synthetic-1",
        as_of=date(2026, 1, 10),
    )
    assert (result.verdict, result.reason) == ("MANUAL_REVIEW", "STALE_INPUT")


def test_bank_holding_boundary() -> None:
    rule = Rule("IPO.BANK_HOLDING.001", "TO_BE_MAPPED", "holding_pct", "LT", "1")
    at_limit = evaluate_rule(
        rule,
        {"holding_pct": Input(Decimal(1), "calc.FM-25")},
        pack_status="APPROVED",
        pack_version="synthetic-1",
    )
    assert at_limit.verdict == "FAIL"
    assert what_would_flip(rule, Decimal(1), quantum=Decimal("0.000001")) == Decimal("0.999999")


def test_maximum_known_and_blocked_limits() -> None:
    result = maximum_permissible(
        {"issuer": Decimal(500), "bank_holding": Decimal(400), "cme": None}
    )
    assert result.status == "PARTIAL"
    assert result.amount == Decimal(400)
    assert result.binding_limit == "bank_holding"
    assert result.blocked_limits == ("cme",)


def test_pack_board_switch_blocks_all_rules() -> None:
    from pathlib import Path

    pack = load_pack(Path(__file__).parents[4] / "policy/packs/synthetic_approved.yaml")
    outcomes = evaluate_pack(pack, {}, board="SME")
    assert all(item.verdict == "MANUAL_REVIEW" for item in outcomes)
    assert all(item.reason == "BOARD_MISMATCH" for item in outcomes)


def test_categorical_flip_to_allowed_rating() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "rating", "GE_ORDINAL", "BBB")
    assert categorical_flip(rule, "BB", rating_scale=("AAA", "AA", "BBB", "BB")) == "BBB"


def test_negative_cap_is_zero_per_d18() -> None:
    result = maximum_permissible({"issuer": Decimal(-10), "cme": Decimal(100)})
    assert result.amount == 0
    assert result.binding_limit == "issuer"
