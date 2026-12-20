"""T-POL-11..100: synthetic mutations with hand-written verdict expectations."""

from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.policy.engine import (
    Check,
    Input,
    Rule,
    evaluate_rule,
    load_pack,
    maximum_permissible,
    sandbox_headroom,
    what_would_flip,
)


def assess(rule: Rule, inputs: dict[str, Input], **overrides: object) -> str:
    options: dict[str, object] = {
        "pack_status": "APPROVED",
        "pack_version": "synthetic-1",
    }
    options.update(overrides)
    return evaluate_rule(rule, inputs, **options).verdict  # type: ignore[arg-type]


NUMERIC_CASES = [
    ("GTE", "9", "FAIL"),
    ("GTE", "9.99", "FAIL"),
    ("GTE", "10", "PASS"),
    ("GTE", "10.01", "PASS"),
    ("GTE", "11", "PASS"),
    ("GT", "9", "FAIL"),
    ("GT", "9.99", "FAIL"),
    ("GT", "10", "FAIL"),
    ("GT", "10.01", "PASS"),
    ("GT", "11", "PASS"),
    ("LTE", "9", "PASS"),
    ("LTE", "9.99", "PASS"),
    ("LTE", "10", "PASS"),
    ("LTE", "10.01", "FAIL"),
    ("LTE", "11", "FAIL"),
    ("LT", "9", "PASS"),
    ("LT", "9.99", "PASS"),
    ("LT", "10", "FAIL"),
    ("LT", "10.01", "FAIL"),
    ("LT", "11", "FAIL"),
    ("EQ", "9", "FAIL"),
    ("EQ", "9.99", "FAIL"),
    ("EQ", "10", "PASS"),
    ("EQ", "10.01", "FAIL"),
    ("EQ", "11", "FAIL"),
    ("NE", "9", "PASS"),
    ("NE", "9.99", "PASS"),
    ("NE", "10", "FAIL"),
    ("NE", "10.01", "PASS"),
    ("NE", "11", "PASS"),
]


@pytest.mark.parametrize(
    ("operator", "actual", "expected"),
    NUMERIC_CASES,
    ids=[f"T-POL-{n:02}" for n in range(11, 41)],
)
def test_numeric_mutations(operator: str, actual: str, expected: str) -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", operator, Decimal(10))
    assert assess(rule, {"x": Input(Decimal(actual), "x")}) == expected


ORDINAL_CASES = [
    ("GE_ORDINAL", "AAA", "PASS"),
    ("GE_ORDINAL", "AA", "PASS"),
    ("GE_ORDINAL", "BBB", "PASS"),
    ("GE_ORDINAL", "BB", "FAIL"),
    ("LE_ORDINAL", "AAA", "FAIL"),
    ("LE_ORDINAL", "AA", "FAIL"),
    ("LE_ORDINAL", "BBB", "PASS"),
    ("LE_ORDINAL", "BB", "PASS"),
]


@pytest.mark.parametrize(
    ("operator", "actual", "expected"),
    ORDINAL_CASES,
    ids=[f"T-POL-{n:02}" for n in range(41, 49)],
)
def test_ordinal_mutations(operator: str, actual: str, expected: str) -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "rating", operator, "BBB")
    assert (
        assess(
            rule,
            {"rating": Input(actual, "rating")},
            rating_scale=("AAA", "AA", "BBB", "BB"),
        )
        == expected
    )


SET_CASES = [
    ("IN", "Stable", "PASS"),
    ("IN", "Positive", "PASS"),
    ("IN", "Negative", "FAIL"),
    ("IN", "Watch", "FAIL"),
    ("NOT_IN", "Stable", "FAIL"),
    ("NOT_IN", "Positive", "FAIL"),
    ("NOT_IN", "Negative", "PASS"),
    ("NOT_IN", "Watch", "PASS"),
]


@pytest.mark.parametrize(
    ("operator", "actual", "expected"),
    SET_CASES,
    ids=[f"T-POL-{n:02}" for n in range(49, 57)],
)
def test_set_mutations(operator: str, actual: str, expected: str) -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "outlook", operator, ("Stable", "Positive"))
    assert assess(rule, {"outlook": Input(actual, "outlook")}) == expected


@pytest.mark.parametrize(
    ("actual", "expected"),
    [("9", "FAIL"), ("10", "PASS"), ("15", "PASS"), ("20", "PASS"), ("21", "FAIL")],
    ids=[f"T-POL-{n:02}" for n in range(57, 62)],
)
def test_between_boundaries(actual: str, expected: str) -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "BETWEEN", (Decimal(10), Decimal(20)))
    assert assess(rule, {"x": Input(Decimal(actual), "x")}) == expected


UNCERTAIN_CASES = [
    ("MISSING", None, "ACCEPTED", "MISSING_INPUT"),
    ("NULL", Input(None, "x"), "ACCEPTED", "MISSING_INPUT"),
    ("BLOCKED", Input(Decimal(1), "x", state="BLOCKED"), "BLOCKED", "BLOCKED"),
    ("CONFLICT", Input(Decimal(1), "x", state="CONFLICT"), "CONFLICT", "CONFLICT"),
    ("STALE", Input(Decimal(1), "x", state="STALE"), "STALE", "STALE"),
    (
        "UNIT_UNKNOWN",
        Input(Decimal(1), "x", state="UNIT_UNKNOWN"),
        "UNIT_UNKNOWN",
        "UNIT_UNKNOWN",
    ),
    (
        "UNAPPROVED",
        Input(Decimal(1), "x", state="UNAPPROVED"),
        "UNAPPROVED",
        "UNAPPROVED",
    ),
    ("DRAFT", Input(Decimal(1), "x"), "DRAFT", "POLICY_NOT_APPROVED"),
    ("UNKNOWN_VERSION", Input(Decimal(1), "x"), "UNKNOWN", "POLICY_NOT_APPROVED"),
    ("WRONG_BOARD", Input(Decimal(1), "x"), "WRONG_BOARD", "BOARD_MISMATCH"),
]


@pytest.mark.parametrize(
    ("label", "item", "status", "reason"),
    UNCERTAIN_CASES,
    ids=[f"T-POL-{n:02}" for n in range(62, 72)],
)
def test_uncertain_inputs(label: str, item: Input | None, status: str, reason: str) -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GTE", Decimal(0))
    inputs = {} if item is None else {"x": item}
    result = evaluate_rule(
        rule,
        inputs,
        pack_status=status if status in {"DRAFT", "UNKNOWN"} else "APPROVED",
        pack_version="" if status == "UNKNOWN" else "synthetic-1",
        board_matches=status != "WRONG_BOARD",
    )
    assert (result.verdict, result.reason) == ("MANUAL_REVIEW", reason), label


def test_t_pol_72_draft_pack_loaded() -> None:
    pack = load_pack(Path(__file__).parents[4] / "policy/packs/mainboard.yaml")
    assert pack.status == "DRAFT"
    assert len(pack.rules) == 24
    assert all(rule.clause_ref == "TO_BE_MAPPED" for rule in pack.rules)


def test_t_pol_73_synthetic_pack_loaded() -> None:
    pack = load_pack(Path(__file__).parents[4] / "policy/packs/synthetic_approved.yaml")
    assert pack.status == "APPROVED"
    assert pack.author != pack.approved_by


def test_t_pol_74_pack_author_cannot_approve(tmp_path: Path) -> None:
    path = tmp_path / "policy.yaml"
    path.write_text(
        "pack: SYNTHETIC\nversion: '1'\nstatus: APPROVED\nboard: MAINBOARD\n"
        "author: same\napproved_by: same\nrules: []\n"
    )
    with pytest.raises(ValueError, match="author"):
        load_pack(path)


def test_t_pol_75_post_allotment_not_yet_testable() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GTE", Decimal(0), phase="POST_ALLOTMENT")
    assert assess(rule, {"x": Input(Decimal(1), "x")}) == "NOT_YET_TESTABLE"


def test_t_pol_76_post_allotment_testable() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GTE", Decimal(0), phase="POST_ALLOTMENT")
    assert assess(rule, {"x": Input(Decimal(1), "x")}, has_allotment=True) == "PASS"


def test_t_pol_77_stale_boundary_fresh() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GTE", Decimal(0), stale_after_days=7)
    assert (
        assess(
            rule,
            {"x": Input(Decimal(1), "x", as_on_date=date(2026, 1, 1))},
            as_of=date(2026, 1, 8),
        )
        == "PASS"
    )


def test_t_pol_78_stale_boundary_expired() -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", "GTE", Decimal(0), stale_after_days=7)
    assert (
        assess(
            rule,
            {"x": Input(Decimal(1), "x", as_on_date=date(2026, 1, 1))},
            as_of=date(2026, 1, 9),
        )
        == "MANUAL_REVIEW"
    )


def test_t_pol_79_all_checks_pass() -> None:
    rule = Rule(
        "SYNTHETIC",
        "TO_BE_MAPPED",
        checks=(Check("a", "GTE", Decimal(0)), Check("b", "GTE", Decimal(0))),
    )
    assert assess(rule, {"a": Input(Decimal(1), "a"), "b": Input(Decimal(2), "b")}) == "PASS"


def test_t_pol_80_one_check_fails() -> None:
    rule = Rule(
        "SYNTHETIC",
        "TO_BE_MAPPED",
        checks=(Check("a", "GTE", Decimal(0)), Check("b", "GTE", Decimal(0))),
    )
    assert assess(rule, {"a": Input(Decimal(1), "a"), "b": Input(Decimal(-1), "b")}) == "FAIL"


def test_t_pol_81_latest_interim_loss_conditional() -> None:
    rule = Rule(
        "SYNTHETIC",
        "TO_BE_MAPPED",
        "years",
        "GT",
        Decimal(0),
        scope="EACH_OF_LAST_3_FULL_YEARS",
        conditional_if=(Check("stub", "LT", Decimal(0)),),
    )
    result = evaluate_rule(
        rule,
        {
            "years": Input((Decimal(1), Decimal(2), Decimal(3)), "years"),
            "stub": Input(Decimal(-1), "stub"),
        },
        pack_status="APPROVED",
        pack_version="synthetic-1",
    )
    assert (result.verdict, result.reason) == ("CONDITIONAL", "LATEST_INTERIM_LOSS")


FLIP_CASES = [
    ("GTE", "9", "10"),
    ("GTE", "10", "9"),
    ("GT", "10", "11"),
    ("GT", "11", "10"),
    ("LTE", "11", "10"),
    ("LTE", "10", "11"),
    ("LT", "10", "9"),
    ("LT", "9", "10"),
    ("EQ", "9", "10"),
    ("NE", "9", "10"),
]


@pytest.mark.parametrize(
    ("operator", "actual", "target"),
    FLIP_CASES,
    ids=[f"T-POL-{n:02}" for n in range(82, 92)],
)
def test_what_would_flip(operator: str, actual: str, target: str) -> None:
    rule = Rule("SYNTHETIC", "TO_BE_MAPPED", "x", operator, Decimal(10))
    changed = what_would_flip(rule, Decimal(actual), quantum=Decimal(1))
    assert changed == Decimal(target)
    original = assess(rule, {"x": Input(Decimal(actual), "x")})
    flipped = assess(rule, {"x": Input(changed, "x")})
    assert original != flipped


@pytest.mark.parametrize(
    ("limits", "status", "amount", "binding", "blocked"),
    [
        ({"issuer": "10"}, "OK", "10", "issuer", ()),
        ({"issuer": "10", "annual": "20"}, "OK", "10", "issuer", ()),
        ({"issuer": "20", "annual": "10"}, "OK", "10", "annual", ()),
        ({"issuer": "10", "annual": None}, "PARTIAL", "10", "issuer", ("annual",)),
        ({"issuer": None}, "BLOCKED", None, None, ("issuer",)),
        ({"issuer": "0", "annual": "10"}, "OK", "0", "issuer", ()),
        ({"issuer": "10", "annual": "10"}, "OK", "10", "issuer", ()),
    ],
    ids=[f"T-POL-{n:02}" for n in range(92, 99)],
)
def test_maximum_cases(
    limits: dict[str, str | None],
    status: str,
    amount: str | None,
    binding: str | None,
    blocked: tuple[str, ...],
) -> None:
    result = maximum_permissible(
        {key: None if value is None else Decimal(value) for key, value in limits.items()}
    )
    assert (
        result.status,
        result.amount,
        result.binding_limit,
        result.blocked_limits,
    ) == (
        status,
        None if amount is None else Decimal(amount),
        binding,
        blocked,
    )


def test_t_pol_99_sandbox_headroom() -> None:
    assert sandbox_headroom({"issuer": Decimal(100), "cme": None}, Decimal(40)) == {
        "issuer": Decimal(60),
        "cme": None,
    }


def test_t_pol_100_sandbox_rejects_negative_amount() -> None:
    with pytest.raises(ValueError, match="Negative"):
        sandbox_headroom({"issuer": Decimal(100)}, Decimal(-1))
