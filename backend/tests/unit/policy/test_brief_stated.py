from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from app.policy.catalog import load_policy_catalog
from app.policy.engine import Input, Pack, Verdict, aggregate_status, evaluate_pack


@pytest.fixture
def brief() -> Pack:
    return load_policy_catalog()["AU_IPO_MAINBOARD"].pack


@pytest.mark.parametrize(
    ("key", "values", "failed"),
    [
        (
            "IPO.RATING.001",
            {"rating.grade": "BBB-", "rating.outlook": "Stable"},
            {"rating.grade": "BB+"},
        ),
        (
            "IPO.MARKET_CAP.001",
            {"calc.FM-16": Decimal("20000000000")},
            {"calc.FM-16": Decimal("19999999999")},
        ),
        (
            "IPO.PROFIT.001",
            {"calc.profit_metric": (Decimal("1"),) * 3},
            {"calc.profit_metric": (Decimal("1"), Decimal("0"), Decimal("1"))},
        ),
        (
            "IPO.FREE_FLOAT.001",
            {"calc.FM-24": Decimal("10")},
            {"calc.FM-24": Decimal("9.99")},
        ),
        (
            "IPO.BANK_HOLDING.001",
            {"calc.FM-25": Decimal("0.99")},
            {"calc.FM-25": Decimal("1")},
        ),
        (
            "IPO.GROUP_CONCENTRATION.001",
            {
                "calc.FM-28.resulting_exposure": Decimal("500000000"),
                "pol.industry_exposure_by_group": Decimal("1"),
                "issuer.industry": "Synthetic",
                "issuer.group_name": "Synthetic",
            },
            {"calc.FM-28.resulting_exposure": Decimal("500000001")},
        ),
        (
            "IPO.STOP_LOSS.001",
            {
                "pol.acquisition_price": Decimal("100"),
                "market.current_price": Decimal("95"),
            },
            {"market.current_price": Decimal("94.99")},
        ),
    ],
)
def test_brief_rule_pass_fail_missing_and_stale(
    brief: Pack, key: str, values: dict[str, Any], failed: dict[str, Any]
) -> None:
    rule = next(rule for rule in brief.rules if rule.rule_key == key)

    def run(data: dict[str, Any], *, stale: bool = False) -> Verdict:
        supplied = {
            name: Input(value, name, state="STALE_INPUT" if stale else "ACCEPTED")
            for name, value in data.items()
        }
        return evaluate_pack(
            brief.__class__(**{**brief.__dict__, "rules": (rule,)}),
            supplied,
            board="MAINBOARD",
            has_allotment=True,
        )[0]

    assert run(values).verdict == "PASS"
    assert run({**values, **failed}).verdict == "FAIL"
    assert run({}).verdict == "MANUAL_REVIEW"
    assert run(values, stale=True).verdict == "MANUAL_REVIEW"
    assert run(values, stale=True).reason == "STALE_INPUT"


def test_brief_pack_can_never_be_compliant(brief: Pack) -> None:
    result = evaluate_pack(brief, {}, board="MAINBOARD")
    assert aggregate_status(result, pack_status=brief.status) == "CONDITIONAL"
    assert all(
        verdict.pack_name == brief.pack and verdict.pack_status == "BRIEF_STATED"
        for verdict in result
    )


def test_approved_local_overlay_replaces_brief_pack(brief: Pack, tmp_path: Path) -> None:
    local = tmp_path / "local"
    local.mkdir()
    (local / "approved.yaml").write_text(
        "pack: AU_IPO_MAINBOARD\nversion: synthetic\nboard: MAINBOARD\n"
        "status: APPROVED\nauthor: synthetic-author\napproved_by: synthetic-owner\n"
        "rules:\n- rule_key: SYNTHETIC.TEST\n  clause_ref: Synthetic page 1\n"
        "  input: synthetic.value\n  operator: GTE\n  threshold: '1'\n",
        encoding="utf-8",
    )
    source = load_policy_catalog(overlay=local)[brief.pack]
    assert source.kind == "overlay"
    assert source.pack.status == "APPROVED"
