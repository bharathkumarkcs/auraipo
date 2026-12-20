"""SYNTHETIC policy rules expose exact missing inputs to the reviewer."""

from decimal import Decimal

from app.policy.engine import Check, Input, Rule, Tier, required_inputs


def test_required_inputs_selects_only_the_active_tier() -> None:
    rule = Rule(
        "SYNTHETIC.TIER",
        "SYNTHETIC",
        tier_input="synthetic.size",
        tiers=(
            Tier(Decimal(100), (Check("synthetic.low", "GTE", Decimal(10)),)),
            Tier(None, (Check("synthetic.high", "GTE", Decimal(20)),)),
        ),
        requires=("synthetic.review",),
    )
    assert required_inputs(rule, {}) == ("synthetic.review", "synthetic.size")
    assert required_inputs(rule, {"synthetic.size": Input(Decimal(100), "SYNTHETIC")}) == (
        "synthetic.review",
        "synthetic.size",
        "synthetic.low",
    )
    assert required_inputs(rule, {"synthetic.size": Input(Decimal(101), "SYNTHETIC")}) == (
        "synthetic.review",
        "synthetic.size",
        "synthetic.high",
    )
