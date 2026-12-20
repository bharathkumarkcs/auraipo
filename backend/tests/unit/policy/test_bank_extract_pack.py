"""Bank policy pack read from the bank's own extract (ADR-0044). All values are SYNTHETIC."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml
from app.policy.bank_figures import BankFigureError, bank_figure_keys, parse_figure
from app.policy.catalog import load_policy_catalog
from app.policy.derived_inputs import derive_public_inputs
from app.policy.engine import (
    BANK_EXTRACT,
    Input,
    Pack,
    Verdict,
    aggregate_status,
    evaluate_pack,
    parse_pack,
)

SYNTHETIC_CLAUSE = "SYNTHETIC policy, page 9"


def _rule(key: str, **extra: Any) -> dict[str, Any]:
    return {
        "rule_key": key,
        "clause_ref": SYNTHETIC_CLAUSE,
        "quote": "SYNTHETIC words",
        **extra,
    }


def _pack_dict(**extra: Any) -> dict[str, Any]:
    rules = [
        _rule(
            "S.RATING",
            checks=[
                {
                    "input": "rating.grade",
                    "operator": "GE_ORDINAL",
                    "threshold": "BBB-",
                },
                {"input": "rating.outlook", "operator": "IN", "threshold": ["Stable"]},
            ],
        ),
        _rule(
            "S.MCAP",
            input="derived.post_issue_mcap_at_cap",
            operator="GTE",
            threshold="1000",
        ),
        _rule(
            "S.PROFIT",
            input="calc.profit_metric",
            operator="GT",
            threshold="0",
            alternatives=[
                {"label": "SYNTHETIC source A", "scope": "EACH_OF_LAST_2_FULL_YEARS"},
                {"label": "SYNTHETIC source B", "scope": "EACH_OF_LAST_3_FULL_YEARS"},
            ],
        ),
        _rule(
            "S.FREE_FLOAT",
            input="derived.offer_pct_of_post_issue",
            operator="GTE",
            threshold="10",
            proxy_note="SYNTHETIC: offer shares stand in for free float",
        ),
        _rule(
            "S.BANK_HOLDING",
            input="derived.bank.holding_pct_post_issue",
            operator="LT",
            threshold="1",
        ),
        _rule(
            "S.GROUP",
            requires=["issuer.industry"],
            limit={"amount": "50", "used": ["bank.industry_group_allotment_rs"]},
        ),
        _rule(
            "S.STOP_LOSS",
            phase="POST_ALLOTMENT",
            input="market.current_price",
            operator="LOSS_WITHIN_PCT",
            threshold="5",
            requires=["pol.acquisition_price"],
            reference_input="issue.price_band_cap",
        ),
        _rule(
            "S.LIMIT.INTERNAL",
            limit={
                "base": "bank.net_worth_rs",
                "pct": "15",
                "used": ["bank.existing_ipo_exposure_rs"],
            },
        ),
    ]
    value: dict[str, Any] = {
        "pack": "SYNTHETIC_BANK",
        "version": "synthetic-extract",
        "status": BANK_EXTRACT,
        "board": "MAINBOARD",
        "author": "synthetic-author",
        "approved_by": None,
        "rating_scale": ["AAA", "AA", "A", "BBB+", "BBB", "BBB-", "BB"],
        "approval_route": {
            "committee": "SYNTHETIC committee",
            "final_approver": "SYNTHETIC",
        },
        "rules": rules,
    }
    value.update(extra)
    return value


def _pack(**extra: Any) -> Pack:
    return parse_pack(yaml.safe_dump(_pack_dict(**extra)).encode(), overlay=True)


def _good_inputs() -> dict[str, Input]:
    d = Decimal
    return {
        "rating.grade": Input("BBB+", "e1"),
        "rating.outlook": Input("Stable", "e2"),
        "derived.post_issue_mcap_at_cap": Input(d("4000"), "e3"),
        "calc.profit_metric": Input((d("-1"), d("2"), d("3")), "e4"),
        "derived.offer_pct_of_post_issue": Input(d("21"), "e5"),
        "derived.bank.holding_pct_post_issue": Input(d("0.5"), "e6"),
        "issuer.industry": Input("SYNTHETIC industry", "e7"),
        "bank.industry_group_allotment_rs": Input(d("10"), "e8"),
        "bank.proposed_application_rs": Input(d("30"), "e9"),
        "bank.net_worth_rs": Input(d("1000"), "e10"),
        "bank.existing_ipo_exposure_rs": Input(d("100"), "e11"),
        "issue.price_band_cap": Input(d("700"), "e12"),
    }


def _by_key(verdicts: tuple[Verdict, ...]) -> dict[str, Verdict]:
    return {item.rule_key: item for item in verdicts}


def _run(inputs: dict[str, Input], **extra: Any) -> dict[str, Verdict]:
    return _by_key(evaluate_pack(_pack(**extra), inputs, board="MAINBOARD"))


def test_bank_extract_status_is_kept_for_an_unapproved_overlay() -> None:
    pack = _pack()
    assert pack.status == BANK_EXTRACT
    assert pack.approval_route == {
        "committee": "SYNTHETIC committee",
        "final_approver": "SYNTHETIC",
    }
    assert _pack(approved_by="synthetic-owner").status == "APPROVED"


def test_bank_extract_rules_need_a_clause_and_a_quote() -> None:
    raw = _pack_dict()
    raw["rules"][0].pop("quote")
    with pytest.raises(ValueError):
        parse_pack(yaml.safe_dump(raw).encode(), overlay=True)


def test_uncertain_policy_text_blocks_an_automated_conclusion() -> None:
    inputs = _good_inputs()
    verdicts = evaluate_pack(_pack(), inputs, board="MAINBOARD")
    by_key = _by_key(verdicts)
    assert by_key["S.MCAP"].verdict == "PASS"
    assert by_key["S.RATING"].quote == "SYNTHETIC words"
    # Every check may pass, yet the deal is never "compliant" on unconfirmed policy words.
    assert aggregate_status(verdicts, pack_status=BANK_EXTRACT) == "MANUAL_REVIEW"
    failing = dict(inputs, **{"rating.grade": Input("BB", "e1")})
    assert aggregate_status(
        evaluate_pack(_pack(), failing, board="MAINBOARD"), pack_status=BANK_EXTRACT
    ) == ("MANUAL_REVIEW")


@pytest.mark.parametrize(
    ("rule_key", "bad_input", "bad_value"),
    [
        ("S.RATING", "rating.grade", "BB"),
        ("S.RATING", "rating.outlook", "Negative"),
        ("S.MCAP", "derived.post_issue_mcap_at_cap", Decimal("999")),
        ("S.FREE_FLOAT", "derived.offer_pct_of_post_issue", Decimal("9.99")),
        ("S.BANK_HOLDING", "derived.bank.holding_pct_post_issue", Decimal("1")),
        ("S.GROUP", "bank.industry_group_allotment_rs", Decimal("21")),
        ("S.LIMIT.INTERNAL", "bank.existing_ipo_exposure_rs", Decimal("121")),
    ],
)
def test_each_check_fails_on_a_breach(rule_key: str, bad_input: str, bad_value: Any) -> None:
    inputs = dict(_good_inputs(), **{bad_input: Input(bad_value, "bad")})
    assert _run(inputs)[rule_key].verdict == "FAIL"


@pytest.mark.parametrize(
    ("rule_key", "missing", "verdict", "reason"),
    [
        ("S.RATING", "rating.grade", "MANUAL_REVIEW", "MISSING_INPUT"),
        ("S.MCAP", "derived.post_issue_mcap_at_cap", "MANUAL_REVIEW", "MISSING_INPUT"),
        ("S.PROFIT", "calc.profit_metric", "MANUAL_REVIEW", "MISSING_INPUT"),
        (
            "S.FREE_FLOAT",
            "derived.offer_pct_of_post_issue",
            "MANUAL_REVIEW",
            "MISSING_INPUT",
        ),
        (
            "S.BANK_HOLDING",
            "derived.bank.holding_pct_post_issue",
            "MANUAL_REVIEW",
            "MISSING_INPUT",
        ),
        (
            "S.GROUP",
            "bank.industry_group_allotment_rs",
            "NOT_YET_TESTABLE",
            "BANK_FIGURE_REQUIRED",
        ),
        ("S.GROUP", "issuer.industry", "MANUAL_REVIEW", "MISSING_INPUT"),
        (
            "S.LIMIT.INTERNAL",
            "bank.net_worth_rs",
            "NOT_YET_TESTABLE",
            "BANK_FIGURE_REQUIRED",
        ),
        (
            "S.LIMIT.INTERNAL",
            "bank.proposed_application_rs",
            "NOT_YET_TESTABLE",
            "BANK_FIGURE_REQUIRED",
        ),
    ],
)
def test_each_check_waits_for_a_missing_input(
    rule_key: str, missing: str, verdict: str, reason: str
) -> None:
    inputs = _good_inputs()
    inputs.pop(missing)
    result = _run(inputs)[rule_key]
    assert (result.verdict, result.reason) == (verdict, reason)


def test_passing_checks_and_the_proxy_is_conditional() -> None:
    result = _run(_good_inputs())
    assert result["S.RATING"].verdict == "PASS"
    assert result["S.BANK_HOLDING"].verdict == "PASS"
    assert result["S.GROUP"].verdict == "PASS"
    assert result["S.LIMIT.INTERNAL"].verdict == "PASS"
    proxy = result["S.FREE_FLOAT"]
    assert (proxy.verdict, proxy.reason) == ("CONDITIONAL", "PROXY_INPUT")


def test_a_conflict_in_the_pack_shows_both_and_goes_to_manual_review() -> None:
    result = _run(_good_inputs())["S.PROFIT"]
    assert (result.verdict, result.reason) == ("MANUAL_REVIEW", "POLICY_CONFLICT")
    assert result.alternatives == (
        ("SYNTHETIC source A", "PASS", None),
        ("SYNTHETIC source B", "FAIL", None),
    )


def test_a_conflict_is_raised_even_when_both_sources_agree() -> None:
    inputs = dict(
        _good_inputs(),
        **{"calc.profit_metric": Input((Decimal("1"), Decimal("2"), Decimal("3")), "e4")},
    )
    result = _run(inputs)["S.PROFIT"]
    assert (result.verdict, result.reason) == ("MANUAL_REVIEW", "POLICY_CONFLICT")
    assert [item[1] for item in result.alternatives] == ["PASS", "PASS"]


def test_limit_rows_give_limit_utilisation_and_headroom() -> None:
    result = _run(_good_inputs())["S.LIMIT.INTERNAL"]
    assert result.limit is not None
    assert result.limit["limit_amount"] == Decimal("150")
    assert result.limit["used"] == Decimal("100")
    assert result.limit["headroom_before"] == Decimal("50")
    assert result.limit["proposed"] == Decimal("30")
    assert result.limit["headroom_after"] == Decimal("20")
    assert result.limit["utilisation_pct_after"] == Decimal("13")


def test_exposure_conflict_between_two_bank_sources() -> None:
    rules = _pack_dict()["rules"]
    rules[-1]["alternatives"] = [
        {
            "label": "SYNTHETIC working",
            "limit": {"used": ["bank.existing_ipo_exposure_rs"]},
        },
        {"label": "SYNTHETIC slide", "limit": {"used": ["bank.cme_outstanding_rs"]}},
    ]
    inputs = dict(_good_inputs(), **{"bank.cme_outstanding_rs": Input(Decimal("140"), "e13")})
    result = _run(inputs, rules=rules)["S.LIMIT.INTERNAL"]
    assert (result.verdict, result.reason) == ("MANUAL_REVIEW", "POLICY_CONFLICT")
    assert result.alternatives == (
        ("SYNTHETIC working", "PASS", None),
        ("SYNTHETIC slide", "FAIL", None),
    )


def test_stop_loss_shows_the_trigger_price_before_allotment() -> None:
    result = _run(_good_inputs())["S.STOP_LOSS"]
    assert result.verdict == "NOT_YET_TESTABLE"
    assert result.detail == {
        "reference_price": Decimal("700"),
        "stop_loss_amount": Decimal("35"),
        "trigger_price": Decimal("665"),
    }


def test_bank_holding_is_derived_from_the_proposal_in_whole_lots() -> None:
    d = Decimal
    inputs = {
        "issue.price_band_cap": Input(d("700"), "cap"),
        "issue.lot_size": Input(d("21"), "lot"),
        "cap.post_issue_shares": Input(d("1000000"), "post"),
        "bank.proposed_application_rs": Input(d("1000000"), "prop"),
    }
    out = derive_public_inputs(inputs, ())
    # 1,000,000 / 700 = 1428.57 shares -> 68 whole lots of 21 = 1428 shares.
    assert out["derived.bank.proposed_shares"].value == d("1428")
    assert out["derived.bank.holding_pct_post_issue"].value == d("0.1428")


def test_bank_figure_keys_include_limit_and_alternative_inputs(tmp_path: Path) -> None:
    keys = bank_figure_keys([_pack()])
    assert "bank.net_worth_rs" in keys
    assert "bank.existing_ipo_exposure_rs" in keys
    assert "bank.industry_group_allotment_rs" in keys
    assert "bank.proposed_application_rs" in keys


def test_amount_figures_are_rupees_and_percent_figures_stay_percent() -> None:
    assert parse_figure("bank.net_worth_rs", "1234567890.12") == Decimal("1234567890.12")
    with pytest.raises(BankFigureError):
        parse_figure("bank.net_worth_rs", "-1")
    with pytest.raises(BankFigureError):
        parse_figure("bank.net_worth_rs", "1.123")
    with pytest.raises(BankFigureError):
        parse_figure("bank.cme_direct_pct_of_ecb", "101")


def test_catalog_loads_a_bank_extract_overlay(tmp_path: Path) -> None:
    local = tmp_path / "local"
    local.mkdir()
    (local / "bank.yaml").write_text(yaml.safe_dump(_pack_dict()), encoding="utf-8")
    source = load_policy_catalog(tmp_path / "none", local)["SYNTHETIC_BANK"]
    assert source.kind == "overlay"
    assert source.pack.status == BANK_EXTRACT


def test_holding_after_allotment_previews_the_full_allotment_case() -> None:
    rules = _pack_dict()["rules"]
    holding = next(rule for rule in rules if rule["rule_key"] == "S.BANK_HOLDING")
    holding.update(
        phase="POST_ALLOTMENT",
        input="derived.bank.allotted_holding_pct",
        preview_input="derived.bank.holding_pct_post_issue",
    )
    inputs = dict(
        _good_inputs(),
        **{"derived.bank.holding_pct_post_issue": Input(Decimal("4"), "e6")},
    )
    result = _run(inputs, rules=rules)["S.BANK_HOLDING"]
    assert (result.verdict, result.reason) == ("NOT_YET_TESTABLE", "AFTER_ALLOTMENT")
    assert result.detail == {
        "holding_pct_if_fully_allotted": Decimal("4"),
        "limit_pct": Decimal("1"),
        "subscription_times_needed": Decimal("4"),
    }
    allotted = dict(inputs, **{"derived.bank.allotted_holding_pct": Input(Decimal("0.4"), "a")})
    after = _by_key(
        evaluate_pack(_pack(rules=rules), allotted, board="MAINBOARD", has_allotment=True)
    )
    assert after["S.BANK_HOLDING"].verdict == "PASS"


def test_conflicting_limit_readings_each_keep_their_figures() -> None:
    rules = _pack_dict()["rules"]
    rules[-1]["alternatives"] = [
        {
            "label": "SYNTHETIC working",
            "limit": {"used": ["bank.existing_ipo_exposure_rs"]},
        },
        {"label": "SYNTHETIC slide", "limit": {"used": ["bank.cme_outstanding_rs"]}},
    ]
    inputs = dict(_good_inputs(), **{"bank.cme_outstanding_rs": Input(Decimal("140"), "e13")})
    result = _run(inputs, rules=rules)["S.LIMIT.INTERNAL"]
    working, slide = result.alternative_limits
    assert working is not None and slide is not None
    assert working["headroom_after"] == Decimal("20")
    assert slide["headroom_after"] == Decimal("-20")


def test_allotted_shares_give_the_holding_after_allotment() -> None:
    d = Decimal
    inputs = {
        "bank.allotted_shares": Input(d("5000"), "allot"),
        "cap.post_issue_shares": Input(d("1000000"), "post"),
    }
    out = derive_public_inputs(inputs, ())
    assert out["derived.bank.allotted_holding_pct"].value == d("0.5")
    assert parse_figure("bank.allotted_shares", "5000") == d("5000")
    with pytest.raises(BankFigureError):
        parse_figure("bank.allotted_shares", "10.5")
