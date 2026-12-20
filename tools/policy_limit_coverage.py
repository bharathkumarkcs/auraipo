"""Write the coverage table for all rules in the committed policy packs."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from app.policy.engine import Check, parse_pack


def _verdict(operator: str, value: Decimal, bound: Decimal) -> str:
    passed = {
        "GTE": value >= bound,
        "GT": value > bound,
        "LTE": value <= bound,
        "LT": value < bound,
        "EQ": value == bound,
        "NE": value != bound,
    }[operator]
    return "PASS" if passed else "FAIL"


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    directory = root / "policy" / "packs"
    lines = [
        "# Policy limit coverage",
        "",
        "SYNTHETIC boundary inputs. The source pack provides the limits; this is code-test evidence, not a bank approval.",
        "Numeric checks are tested in isolation. A full rule may still need a person, an accepted fact, or a policy mapping.",
        "This table covers the five committed non-synthetic packs. A confidential local bank overlay is excluded because bank_package values may not be copied into a report or test; its limits require review inside the approved environment.",
        "",
        "| Pack | Rule | Test id | Verdict logic | Missing input when untestable | One below / equal / one above |",
        "|---|---|---|---|---|---|",
    ]
    numeric_count = 0
    tier_count = 0
    stop_loss_count = 0
    manual_count = 0
    for filename in (
        "brief_stated.yaml",
        "mainboard.yaml",
        "public_regulatory.yaml",
        "public_regulatory_sme.yaml",
        "sme.yaml",
    ):
        pack = parse_pack((directory / filename).read_bytes())
        for rule in pack.rules:
            checks: list[tuple[str, Check]] = []
            if rule.input and rule.operator and rule.threshold is not None:
                checks.append(
                    ("base", Check(rule.input, rule.operator, rule.threshold))
                )
            checks.extend(("check", check) for check in rule.checks)
            for index, tier in enumerate(rule.tiers, 1):
                checks.extend((f"tier-{index}", check) for check in tier.checks)
                if tier.upto is not None:
                    tier_count += 1
                    cutoff = tier.upto
                    lines.append(
                        f"| {filename} | {rule.rule_key} | test_tier_cutoff_exact_boundary:tier-{index} | "
                        f"{rule.tier_input} <= {cutoff} selects tier {index} | "
                        f"{rule.tier_input} | "
                        f"{cutoff - 1} tier {index} / {cutoff} tier {index} / "
                        f"{cutoff + 1} tier {index + 1} |"
                    )
            numeric_rows = 0
            for label, check in checks:
                if check.operator not in {
                    "GTE",
                    "GT",
                    "LTE",
                    "LT",
                    "EQ",
                    "NE",
                    "BETWEEN",
                }:
                    continue
                numeric_rows += 1
                needed = ", ".join(
                    dict.fromkeys(
                        (
                            *rule.requires,
                            *((rule.tier_input,) if rule.tier_input else ()),
                            check.input,
                        )
                    )
                )
                bounds = (
                    check.threshold
                    if isinstance(check.threshold, tuple)
                    else (check.threshold,)
                )
                for side, raw in enumerate(bounds):
                    bound = Decimal(str(raw))
                    values = (bound - 1, bound, bound + 1)
                    if check.operator == "BETWEEN":
                        lo, hi = (Decimal(str(item)) for item in bounds)
                        verdicts = tuple(
                            "PASS" if lo <= value <= hi else "FAIL" for value in values
                        )
                    else:
                        verdicts = tuple(
                            _verdict(check.operator, value, bound) for value in values
                        )
                    case = f"{filename}:{rule.rule_key}:{label}:{side}"
                    boundary = " / ".join(
                        f"{value} {verdict}" for value, verdict in zip(values, verdicts)
                    )
                    lines.append(
                        f"| {filename} | {rule.rule_key} | {case} | "
                        f"{check.input} {check.operator} {check.threshold} | {needed} | {boundary} |"
                    )
                    numeric_count += 1
            if any(check.operator == "LOSS_WITHIN_PCT" for _, check in checks):
                assert isinstance(rule.threshold, Decimal)
                acquisition = Decimal(100)
                boundary = acquisition * (Decimal(1) - rule.threshold / Decimal(100))
                lines.append(
                    f"| {filename} | {rule.rule_key} | test_stop_loss_exact_boundary_from_committed_pack | "
                    f"current price >= acquisition price less {rule.threshold}% | "
                    "market.current_price, pol.acquisition_price, allotment state | "
                    f"{boundary - 1} FAIL / {boundary} PASS / {boundary + 1} PASS |"
                )
                stop_loss_count += 1
            elif numeric_rows == 0:
                needed = ", ".join(
                    dict.fromkeys(
                        (
                            *rule.requires,
                            *(rule.limit.inputs() if rule.limit else ()),
                            *((rule.input,) if rule.input else ()),
                        )
                    )
                )
                logic = (
                    "TO_BE_MAPPED"
                    if rule.clause_ref == "TO_BE_MAPPED"
                    else (
                        "reviewer attestation"
                        if rule.attestation
                        else "no numeric limit"
                    )
                )
                lines.append(
                    f"| {filename} | {rule.rule_key} | manual review | {logic} | "
                    f"{needed or 'Not available'} | Not applicable: no numeric boundary |"
                )
                manual_count += 1
    total = numeric_count + tier_count + stop_loss_count + manual_count
    lines.extend(
        (
            "",
            (
                f"Coverage rows: {total}/{total} committed-pack cases listed: "
                f"{numeric_count} numeric bound rows, {tier_count} tier cutoffs, "
                f"{stop_loss_count} stop-loss row, {manual_count} nonnumeric or unmapped rows."
            ),
            "The numeric and tier test functions cover the boundary cases. Manual rows remain for a person; they are listed, not counted as passing verdicts.",
        )
    )
    report = root / "reports" / "policy_limit_coverage.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{report}: {total} rule/check rows")


if __name__ == "__main__":
    main()
