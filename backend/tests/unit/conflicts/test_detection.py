"""T-CNF-01..30: Tonbo and labelled SYNTHETIC conflict cases."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from app.conflicts.detector import Candidate, ConflictDecision, detect_conflict


def c(
    candidate_id: str,
    value: str | None,
    *,
    document: str | None = None,
    tier: int = 1,
    unit: str = "INR",
    basis: str = "RESTATED",
    scope: str = "CONSOLIDATED",
    period: str = "FY2026",
    definition: str | None = None,
) -> Candidate:
    return Candidate(
        candidate_id,
        "SYNTHETIC.field",
        document or candidate_id,
        tier,
        None if value is None else Decimal(value),
        unit=unit,
        basis=basis,
        scope=scope,
        period=period,
        definition=definition,
    )


@pytest.mark.parametrize("case_index", range(3), ids=[f"T-CNF-{n:02}" for n in range(1, 4)])
def test_tonbo_planted(case_index: int) -> None:
    cases = yaml.safe_load((Path(__file__).parents[4] / "eval/planted/conflicts.yaml").read_text())
    case = cases[case_index]
    left = case["left"]
    right = case["right"]
    candidates = (
        Candidate(
            left["id"],
            case["field_key"],
            left["document"],
            left["tier"],
            Decimal(left["value"]),
            unit=left["unit"],
            basis=left.get("basis", "RESTATED"),
        ),
        Candidate(
            right["id"],
            case["field_key"],
            right["document"],
            right["tier"],
            Decimal(right["value"]),
            unit=right["unit"],
            basis=right.get("basis", "RESTATED"),
        ),
    )
    known = {
        key: Decimal(value) * Decimal("10000000")
        for key, value in case.get("adjustment", {}).items()
    }
    conflict = detect_conflict(candidates, known_adjustments=known)
    assert conflict is not None
    assert conflict.kind == case["expected"]
    assert conflict.status == "OPEN"
    assert conflict.suggested_candidate_id == left["id"]
    assert len(conflict.candidates) == 2


@pytest.mark.parametrize(
    ("ratio", "expected"),
    [
        ("10", "UNIT"),
        ("100", "UNIT"),
        ("1000", "UNIT"),
        ("100000", "UNIT"),
        ("1000000", "UNIT"),
        ("10000000", "UNIT"),
        ("10.09", "UNIT"),
    ],
    ids=[f"T-CNF-{n:02}" for n in range(4, 11)],
)
def test_unit_ratios(ratio: str, expected: str) -> None:
    conflict = detect_conflict((c("a", ratio), c("b", "1")))
    assert conflict is not None and conflict.kind == expected


@pytest.mark.parametrize(
    ("case_id", "left", "right", "expected"),
    [
        ("T-CNF-11", {"basis": "RESTATED"}, {"basis": "REPORTED"}, "BASIS"),
        ("T-CNF-12", {"scope": "CONSOLIDATED"}, {"scope": "STANDALONE"}, "BASIS"),
        ("T-CNF-13", {"period": "FY2026"}, {"period": "FY2025"}, "PERIOD"),
        ("T-CNF-14", {}, {}, "VALUE"),
        ("T-CNF-15", {}, {"value": None}, "MISSING_IN_SOURCE"),
    ],
)
def test_kinds(
    case_id: str,
    left: dict[str, str | None],
    right: dict[str, str | None],
    expected: str,
) -> None:
    first = c(
        "a",
        "1",
        basis=left.get("basis") or "RESTATED",
        scope=left.get("scope") or "CONSOLIDATED",
        period=left.get("period") or "FY2026",
    )
    second_value = right.pop("value", "2")
    second = c(
        "b",
        second_value,
        basis=right.get("basis") or "RESTATED",
        scope=right.get("scope") or "CONSOLIDATED",
        period=right.get("period") or "FY2026",
    )
    conflict = detect_conflict((first, second))
    assert conflict is not None and conflict.kind == expected, case_id


def test_t_cnf_16_equal_canonical_values_no_conflict() -> None:
    assert detect_conflict((c("a", "1", unit="CRORE"), c("b", "100", unit="LAKH"))) is None


def test_t_cnf_17_same_value_no_conflict() -> None:
    assert detect_conflict((c("a", "1"), c("b", "1"))) is None


def test_t_cnf_18_same_document_not_compared() -> None:
    assert detect_conflict((c("a", "1", document="same"), c("b", "2", document="same"))) is None


def test_same_document_distinct_pages_with_identical_values_agree() -> None:
    item = replace(c("a", "100"), pdf_page_index=4)
    assert detect_conflict((item, replace(item, candidate_id="b", pdf_page_index=8))) is None


def test_equivalent_thousand_and_crore_values_agree() -> None:
    assert detect_conflict((c("a", "20000", unit="THOUSAND"), c("b", "2", unit="CRORE"))) is None


def test_period_priority_preserves_unit_conflict_within_one_period() -> None:
    conflict = detect_conflict((c("a", "100"), c("b", "1000")))
    assert conflict is not None and conflict.kind == "UNIT"


def test_equal_digits_in_per_share_and_totals_conflict() -> None:
    conflict = detect_conflict((c("a", "12", unit="INR_PER_SHARE"), c("b", "12")))
    assert conflict is not None and conflict.kind == "UNIT"


def test_t_cnf_19_outside_unit_window_is_value() -> None:
    result = detect_conflict((c("a", "10.2"), c("b", "1")))
    assert result is not None and result.kind == "VALUE"


def test_t_cnf_20_definition_uses_known_adjustment() -> None:
    result = detect_conflict(
        (c("a", "10"), c("b", "9")), known_adjustments={"DISCOUNT": Decimal(1)}
    )
    assert result is not None and result.kind == "DEFINITION"
    assert result.causes == ("DISCOUNT",)


def test_canonical_amount_keeps_digits_beyond_default_decimal_precision() -> None:
    amount = c("a", "123456789012345678901234567890.01", unit="THOUSAND")
    assert amount.canonical_value == Decimal("123456789012345678901234567890010")


@pytest.mark.parametrize(
    ("critical", "left", "right", "material"),
    [
        (True, "100", "100.01", True),
        (False, "100", "100.1", False),
        (False, "100", "100.5", True),
        (False, "100", "101", True),
    ],
    ids=[f"T-CNF-{n:02}" for n in range(21, 25)],
)
def test_materiality(critical: bool, left: str, right: str, material: bool) -> None:
    result = detect_conflict((c("a", left), c("b", right)), critical=critical)
    assert result is not None and result.material is material


@pytest.mark.parametrize(
    ("tiers", "suggested"),
    [((1, 5), "a"), ((5, 1), "b"), ((2, 2), "a")],
    ids=[f"T-CNF-{n:02}" for n in range(25, 28)],
)
def test_ladder_is_suggestion(tiers: tuple[int, int], suggested: str) -> None:
    result = detect_conflict((c("a", "1", tier=tiers[0]), c("b", "2", tier=tiers[1])))
    assert result is not None and result.suggested_candidate_id == suggested
    assert result.status == "OPEN"


def test_t_cnf_28_reason_too_short_rejected() -> None:
    conflict = detect_conflict((c("a", "1"), c("b", "2")))
    assert conflict is not None
    with pytest.raises(ValueError, match="reason"):
        ConflictDecision(conflict, "a", "too short", "reviewer")


def test_t_cnf_29_decision_keeps_both_candidates() -> None:
    conflict = detect_conflict((c("a", "1"), c("b", "2")))
    assert conflict is not None
    decision = ConflictDecision(conflict, "b", "Verified against source page", "reviewer")
    assert tuple(item.candidate_id for item in decision.conflict.candidates) == (
        "a",
        "b",
    )
    assert decision.conflict.status == "OPEN"


def test_t_cnf_30_invalid_candidate_rejected() -> None:
    conflict = detect_conflict((c("a", "1"), c("b", "2")))
    assert conflict is not None
    with pytest.raises(ValueError, match="candidate"):
        ConflictDecision(conflict, "absent", "Verified against source page", "reviewer")


def test_both_sources_missing_is_missing_field_not_conflict() -> None:
    assert detect_conflict((c("a", None), c("b", None))) is None


def test_negative_unit_ratio_is_detected() -> None:
    result = detect_conflict((c("a", "-100"), c("b", "-10")))
    assert result is not None and result.kind == "UNIT"
