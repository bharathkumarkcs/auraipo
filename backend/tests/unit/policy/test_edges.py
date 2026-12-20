"""Policy input, pack, operator and boundary edge cases beyond T-POL-01..100."""

from decimal import Decimal
from pathlib import Path

import pytest
from app.policy.engine import (
    Input,
    Rule,
    categorical_flip,
    evaluate_rule,
    load_pack,
    what_would_flip,
)

PACK_PREFIX = "pack: SYNTHETIC\nversion: '1'\nstatus: DRAFT\nboard: MAINBOARD\n"


def verdict(rule: Rule, value: Input | None = None) -> str:
    inputs = {} if value is None else {"x": value}
    return evaluate_rule(rule, inputs, pack_status="APPROVED", pack_version="SYNTHETIC-1").verdict


@pytest.mark.parametrize("value", [1, [Decimal(1)], (Decimal(1), "2")])
def test_policy_input_rejects_non_decimal_numbers(value: object) -> None:
    with pytest.raises(TypeError):
        Input(value, "SYNTHETIC.evidence")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ("not-a-mapping", "Invalid policy pack"),
        (
            PACK_PREFIX + "rules:\n  - {rule_key: x, clause_ref: invented, input: x, "
            "operator: GTE, threshold: '0'}\n",
            "Unverified clause",
        ),
        (
            PACK_PREFIX + "rules:\n  - {rule_key: x, clause_ref: TO_BE_MAPPED, input: x, "
            "operator: BAD, threshold: '0'}\n",
            "Unknown operator",
        ),
        (
            "pack: SYNTHETIC\nversion: '1'\nstatus: UNKNOWN\nboard: MAINBOARD\nrules: []\n",
            "Invalid pack status",
        ),
        (
            PACK_PREFIX + "rules:\n  - {rule_key: x, clause_ref: TO_BE_MAPPED, input: x, "
            "operator: GTE, threshold: 1}\n",
            "quoted decimal strings",
        ),
    ],
)
def test_malformed_pack_rejected(tmp_path: Path, body: str, error: str) -> None:
    pack = tmp_path / "SYNTHETIC.yaml"
    pack.write_text(body, encoding="utf-8")
    with pytest.raises((ValueError, TypeError), match=error):
        load_pack(pack)


def test_invalid_check_operator_in_pack_rejected(tmp_path: Path) -> None:
    pack = tmp_path / "SYNTHETIC.yaml"
    pack.write_text(
        PACK_PREFIX + "rules:\n  - rule_key: x\n    clause_ref: TO_BE_MAPPED\n"
        "    checks:\n      - {input: x, operator: BAD, threshold: '1'}\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Unknown operator"):
        load_pack(pack)


@pytest.mark.parametrize(
    ("rule", "item", "error"),
    [
        (
            Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GTE", Decimal(1)),
            Input("word", "e"),
            "Numeric comparison needs Decimal",
        ),
        (
            Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "BETWEEN", ("1",)),
            Input(Decimal(1), "e"),
            "BETWEEN needs two bounds",
        ),
        (
            Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GTE", ("1", "2")),
            Input(Decimal(1), "e"),
            "Numeric threshold needs Decimal",
        ),
        (
            Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "IN", "Stable"),
            Input("Stable", "e"),
            "Set operator needs list",
        ),
        (
            Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GE_ORDINAL", Decimal(1)),
            Input("BBB", "e"),
            "Ordinal threshold needs name",
        ),
    ],
)
def test_invalid_operator_operands(rule: Rule, item: Input, error: str) -> None:
    with pytest.raises((TypeError, ValueError), match=error):
        evaluate_rule(rule, {"x": item}, pack_status="APPROVED", pack_version="SYNTHETIC-1")


def test_no_check_requires_manual_review() -> None:
    assert verdict(Rule("SYNTHETIC", "TO_BE_MAPPED")) == "MANUAL_REVIEW"


def test_post_allotment_informational_input_can_pass() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", input="x", phase="POST_ALLOTMENT")
    result = evaluate_rule(
        rule,
        {"x": Input(Decimal(95), "SYNTHETIC.e")},
        pack_status="APPROVED",
        pack_version="SYNTHETIC-1",
        has_allotment=True,
    )
    assert result.verdict == "PASS"


def test_profit_scope_requires_three_years() -> None:
    rule = Rule(
        "SYNTHETIC",
        "TO_BE_MAPPED",
        "x",
        "GT",
        Decimal(0),
        scope="EACH_OF_LAST_3_FULL_YEARS",
    )
    with pytest.raises(ValueError, match="Three full years"):
        verdict(rule, Input(Decimal(1), "SYNTHETIC.e"))


@pytest.mark.parametrize("quantum", [Decimal(0), Decimal(-1)])
def test_numeric_flip_rejects_invalid_quantum(quantum: Decimal) -> None:
    with pytest.raises(ValueError, match="quantum"):
        what_would_flip(
            Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GTE", Decimal(1)),
            Decimal(0),
            quantum=quantum,
        )


def test_numeric_flip_rejects_set_operator() -> None:
    with pytest.raises(ValueError, match="boundary"):
        what_would_flip(
            Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "IN", Decimal(1)),
            Decimal(0),
            quantum=Decimal(1),
        )


def test_categorical_flip_reaches_allowed_member() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "IN", ("Stable",))
    assert categorical_flip(rule, "Negative") == "Stable"


def test_categorical_flip_rejects_undefined_outside_universe() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "IN", ("Stable",))
    with pytest.raises(ValueError, match="universe"):
        categorical_flip(rule, "Stable")


def test_categorical_flip_rejects_empty_set() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "IN", ())
    with pytest.raises(ValueError, match="Empty"):
        categorical_flip(rule, "Negative")


def test_ordinal_flip_in_other_direction() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "LE_ORDINAL", "BBB")
    assert categorical_flip(rule, "BBB", rating_scale=("AAA", "AA", "BBB", "BB")) == "AA"


def test_ordinal_flip_rejects_missing_adjacent_grade() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GE_ORDINAL", "BB")
    with pytest.raises(ValueError, match="adjacent"):
        categorical_flip(rule, "BB", rating_scale=("AAA", "BB"))


def test_categorical_flip_rejects_unsupported_operator() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GTE", Decimal(1))
    with pytest.raises(ValueError, match="categorical"):
        categorical_flip(rule, "BBB")
