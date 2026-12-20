"""SYNTHETIC boundary inputs for every numeric check in committed mainboard packs."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from app.policy.engine import Check, Input, Rule, _tier_checks, evaluate_rule, parse_pack

PACKS = Path(__file__).resolve().parents[4] / "policy" / "packs"
NUMERIC = {"GTE", "GT", "LTE", "LT", "EQ", "NE", "BETWEEN"}


def _checks() -> list[tuple[str, Check]]:
    cases: list[tuple[str, Check]] = []
    for filename in (
        "brief_stated.yaml",
        "mainboard.yaml",
        "public_regulatory.yaml",
        "public_regulatory_sme.yaml",
        "sme.yaml",
    ):
        pack = parse_pack((PACKS / filename).read_bytes())
        for rule in pack.rules:
            checks = list(rule.checks)
            if rule.input and rule.operator and rule.threshold is not None:
                checks.append(Check(rule.input, rule.operator, rule.threshold))
            for tier in rule.tiers:
                checks.extend(tier.checks)
            for check in checks:
                if check.operator in NUMERIC:
                    cases.append((f"{filename}:{rule.rule_key}:{len(cases)}", check))
    return cases


@pytest.mark.parametrize("case_id,check", _checks(), ids=lambda item: str(item))
def test_each_pack_numeric_limit_exact_and_adjacent(case_id: str, check: Check) -> None:
    assert case_id
    rule = Rule(
        case_id, "SYNTHETIC", input=check.input, operator=check.operator, threshold=check.threshold
    )
    threshold = check.threshold
    bounds = threshold if isinstance(threshold, tuple) else (threshold,)
    for raw_bound in bounds:
        bound = Decimal(str(raw_bound))
        for offset in (Decimal(-1), Decimal(0), Decimal(1)):
            actual = bound + offset
            result = evaluate_rule(
                rule,
                {check.input: Input(actual, "SYNTHETIC")},
                pack_status="APPROVED",
                pack_version="SYNTHETIC",
            )
            if check.operator == "BETWEEN":
                lo, hi = (Decimal(str(value)) for value in bounds)
                expected = lo <= actual <= hi
            else:
                expected = {
                    "GTE": actual >= bound,
                    "GT": actual > bound,
                    "LTE": actual <= bound,
                    "LT": actual < bound,
                    "EQ": actual == bound,
                    "NE": actual != bound,
                }[check.operator]
            assert result.verdict == ("PASS" if expected else "FAIL")


def test_stop_loss_exact_boundary_from_committed_pack() -> None:
    pack = parse_pack((PACKS / "brief_stated.yaml").read_bytes())
    rule = next(item for item in pack.rules if item.rule_key == "IPO.STOP_LOSS.001")
    acquisition = Decimal(100)  # SYNTHETIC input
    assert isinstance(rule.threshold, Decimal)
    boundary = acquisition * (Decimal(1) - rule.threshold / Decimal(100))
    for offset, expected in ((Decimal(-1), "FAIL"), (Decimal(0), "PASS"), (Decimal(1), "PASS")):
        result = evaluate_rule(
            rule,
            {
                "market.current_price": Input(boundary + offset, "SYNTHETIC"),
                "pol.acquisition_price": Input(acquisition, "SYNTHETIC"),
            },
            pack_status="APPROVED",
            pack_version="SYNTHETIC",
            has_allotment=True,
        )
        assert result.verdict == expected


def _tier_cases() -> list[tuple[str, Rule, int]]:
    cases: list[tuple[str, Rule, int]] = []
    for filename in ("public_regulatory.yaml", "public_regulatory_sme.yaml"):
        pack = parse_pack((PACKS / filename).read_bytes())
        for rule in pack.rules:
            for index, tier in enumerate(rule.tiers):
                if tier.upto is not None:
                    cases.append((f"{filename}:{rule.rule_key}:tier-{index + 1}", rule, index))
    return cases


@pytest.mark.parametrize("case_id,rule,index", _tier_cases(), ids=lambda item: str(item))
def test_tier_cutoff_exact_boundary(case_id: str, rule: Rule, index: int) -> None:
    assert case_id
    tier = rule.tiers[index]
    assert tier.upto is not None
    assert _tier_checks(rule, Input(tier.upto - 1, "SYNTHETIC")) == tier.checks
    assert _tier_checks(rule, Input(tier.upto, "SYNTHETIC")) == tier.checks
    assert _tier_checks(rule, Input(tier.upto + 1, "SYNTHETIC")) == rule.tiers[index + 1].checks
