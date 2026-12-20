from datetime import date, timedelta
from decimal import Decimal

import pytest
from app.policy.catalog import PACKS_DIR
from app.policy.engine import (
    Input,
    Rule,
    Verdict,
    aggregate_status,
    evaluate_pack,
    evaluate_rule,
    load_pack,
)

SYNTHETIC_RULES = (
    "rating",
    "market_cap",
    "profit_history",
    "profit_history_technology",
    "free_float",
    "bank_holding",
    "industry_group_concentration",
    "stop_loss",
    "defaulter_attestation",
    "no_material_legal_cases",
    "no_default_lookback",
    "recognised_exchange",
    "no_conflict_of_interest",
    "total_subscription_limit",
    "single_issue_limit",
    "statutory_shareholding_cap",
    "capital_market_exposure_total",
    "capital_market_exposure_direct",
    "single_borrower_limit",
    "group_borrower_limit",
    "sme_profit_history",
    "sme_free_float",
    "sme_bank_holding",
    "sme_internal_limit",
    "sme_lookback_period",
    "approval_route",
)


@pytest.mark.parametrize("rule_key", SYNTHETIC_RULES)
@pytest.mark.parametrize(
    "case, expected",
    [
        ("pass", "PASS"),
        ("fail", "FAIL"),
        ("missing", "MANUAL_REVIEW"),
        ("stale", "MANUAL_REVIEW"),
        ("unapproved", "MANUAL_REVIEW"),
    ],
)
def test_synthetic_rule_families_cover_verdict_states(
    rule_key: str, case: str, expected: str
) -> None:
    today = date(2026, 1, 1)
    rule = Rule(
        rule_key,
        "SYNTHETIC clause, page 1",
        "synthetic.value",
        "GTE",
        Decimal("5"),
        stale_after_days=1,
    )
    inputs = (
        {}
        if case == "missing"
        else {
            "synthetic.value": Input(
                Decimal("10") if case == "pass" else Decimal("1"),
                "synthetic-evidence",
                as_on_date=today - timedelta(days=2) if case == "stale" else today,
            )
        }
    )
    verdict = evaluate_rule(
        rule,
        inputs,
        pack_status="DRAFT" if case == "unapproved" else "APPROVED",
        pack_version="synthetic",
        as_of=today,
    )
    if case == "stale":
        expected = "MANUAL_REVIEW"
    assert verdict.verdict == expected


@pytest.mark.parametrize(
    "item, expected",
    [
        (None, "MANUAL_REVIEW"),
        (Input("NOT_CONFIRMED", "synthetic"), "MANUAL_REVIEW"),
        (Input("CONFIRMED", "synthetic"), "MANUAL_REVIEW"),
        (Input("CONFIRMED", "synthetic", note="synthetic reviewer note"), "PASS"),
    ],
)
def test_attestation_requires_explicit_confirmation_and_note(
    item: Input | None, expected: str
) -> None:
    rule = Rule(
        "defaulter_attestation",
        "SYNTHETIC clause, page 1",
        input="attestation.defaulter",
        attestation=True,
    )
    inputs = {} if item is None else {"attestation.defaulter": item}
    result = evaluate_rule(rule, inputs, pack_status="APPROVED", pack_version="synthetic")
    assert result.verdict == expected


@pytest.mark.parametrize(
    "verdicts, expected",
    [
        (("PASS",), "COMPLIANT"),
        (("FAIL",), "BREACHED"),
        (("CONDITIONAL",), "CONDITIONAL"),
        (("NOT_YET_TESTABLE",), "MANUAL_REVIEW"),
        (("PASS", "MANUAL_REVIEW"), "MANUAL_REVIEW"),
    ],
)
def test_deal_status_aggregates_conservatively(verdicts: tuple[str, ...], expected: str) -> None:
    rows = tuple(
        Verdict(key, "SYNTHETIC clause, page 1", item, None, None, None, (), "synthetic")  # type: ignore[arg-type]
        for key, item in enumerate(verdicts)
    )
    assert aggregate_status(rows) == expected


def test_committed_packs_cover_required_groups_without_asserting_bank_values() -> None:
    mainboard = load_pack(PACKS_DIR / "mainboard.yaml")
    sme = load_pack(PACKS_DIR / "sme.yaml")
    mainboard_keys = {rule.rule_key for rule in mainboard.rules}
    sme_keys = {rule.rule_key for rule in sme.rules}
    assert {
        "IPO.PROFIT.TECH_VARIANT.001",
        "IPO.DEFAULTER_LIST.001",
        "IPO.LEGAL_CASES.001",
        "IPO.DEFAULT_LOOKBACK.001",
        "IPO.RECOGNISED_EXCHANGE.001",
        "IPO.CONFLICT_OF_INTEREST.001",
        "IPO.INTERNAL_LIMIT.TOTAL_SUBSCRIPTION.001",
        "IPO.INTERNAL_LIMIT.SINGLE_ISSUE.001",
        "IPO.REGULATORY.STATUTORY_SHAREHOLDING.001",
        "IPO.REGULATORY.CME_TOTAL.001",
        "IPO.REGULATORY.CME_DIRECT.001",
        "IPO.REGULATORY.SINGLE_BORROWER.001",
        "IPO.REGULATORY.GROUP_BORROWER.001",
    } <= mainboard_keys
    assert {
        "IPO.SME.PROFIT_HISTORY.001",
        "IPO.SME.FREE_FLOAT.001",
        "IPO.SME.BANK_HOLDING.001",
        "IPO.SME.INTERNAL_LIMIT.001",
        "IPO.SME.LOOKBACK_PERIOD.001",
    } <= sme_keys
    assert all(
        item.verdict == "NOT_YET_TESTABLE"
        for item in evaluate_pack(mainboard, {}, board="MAINBOARD")
    )
    assert all(item.verdict == "NOT_YET_TESTABLE" for item in evaluate_pack(sme, {}, board="SME"))
