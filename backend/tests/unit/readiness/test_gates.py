"""T-RDY-01..20: six gates, six exception categories and export control."""

import pytest
from app.readiness.gates import (
    ExceptionSignal,
    ReadinessInput,
    evaluate_readiness,
    make_exception,
)


def ready(**changes: object) -> ReadinessInput:
    values: dict[str, object] = dict(
        mandatory_fields=frozenset({"SYNTHETIC.price"}),
        covered_fields=frozenset({"SYNTHETIC.price"}),
        open_conflicts=(),
        required_rules=frozenset({"SYNTHETIC.rule"}),
        run_rules=frozenset({"SYNTHETIC.rule"}),
        policy_approved=True,
        note_claims=("claim-1",),
        cited_claims=frozenset({"claim-1"}),
        maker_id="maker",
        checker_id="checker",
    )
    values.update(changes)
    return ReadinessInput(**values)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("case_id", "change", "gate"),
    [
        ("T-RDY-01", {"covered_fields": frozenset()}, "MANDATORY_FIELDS"),
        ("T-RDY-02", {"open_conflicts": ("conflict-1",)}, "CONFLICTS"),
        ("T-RDY-03", {"run_rules": frozenset()}, "RULES_RUN"),
        ("T-RDY-04", {"policy_approved": False}, "POLICY_APPROVED"),
        ("T-RDY-05", {"cited_claims": frozenset()}, "CLAIMS_CITED"),
        ("T-RDY-06", {"checker_id": None}, "MAKER_CHECKER"),
    ],
)
def test_each_gate(case_id: str, change: dict[str, object], gate: str) -> None:
    result = evaluate_readiness(ready(**change))
    assert result.open_gates == (gate,), case_id
    assert not result.can_export_final


def test_t_rdy_07_all_gates_closed() -> None:
    assert evaluate_readiness(ready()).open_gates == ()


def test_t_rdy_08_draft_watermark_names_open_gate() -> None:
    result = evaluate_readiness(ready(policy_approved=False))
    assert result.draft_watermark == "DRAFT: gates open (POLICY_APPROVED)"


def test_t_rdy_09_final_export_blocked() -> None:
    with pytest.raises(ValueError, match="gates open"):
        evaluate_readiness(ready(run_rules=frozenset())).assert_final_export()


def test_t_rdy_10_final_export_allowed() -> None:
    evaluate_readiness(ready()).assert_final_export()


@pytest.mark.parametrize(
    ("category", "case_id"),
    [
        ("MISSING", "T-RDY-11"),
        ("CONFLICTING", "T-RDY-12"),
        ("STALE", "T-RDY-13"),
        ("UNSUPPORTED", "T-RDY-14"),
        ("LOW_CONFIDENCE", "T-RDY-15"),
        ("POLICY_BREACH", "T-RDY-16"),
    ],
)
def test_six_exception_categories(category: str, case_id: str) -> None:
    result = make_exception(
        ExceptionSignal(
            category,
            "SYNTHETIC.ref",
            "code",
            "field",
            12,
            "Review source",
            "analyst",
            "HIGH",
        )
    )
    assert result.category == category, case_id
    assert (result.status, result.owner, result.pdf_page_index) == (
        "OPEN",
        "analyst",
        12,
    )


def test_t_rdy_17_exception_requires_action_link() -> None:
    with pytest.raises(ValueError, match="action"):
        make_exception(
            ExceptionSignal("MISSING", "ref", "code", "field", None, "", "analyst", "HIGH")
        )


def test_t_rdy_18_unknown_category_rejected() -> None:
    with pytest.raises(ValueError, match="category"):
        make_exception(
            ExceptionSignal("UNKNOWN", "ref", "code", "field", None, "Review", "analyst", "HIGH")
        )


def test_t_rdy_19_same_maker_checker_keeps_gate_open() -> None:
    assert evaluate_readiness(ready(checker_id="maker")).open_gates == ("MAKER_CHECKER",)


def test_t_rdy_20_all_six_gates_open() -> None:
    result = evaluate_readiness(
        ready(
            covered_fields=frozenset(),
            open_conflicts=("c",),
            run_rules=frozenset(),
            policy_approved=False,
            cited_claims=frozenset(),
            maker_id=None,
            checker_id=None,
        )
    )
    assert len(result.open_gates) == 6
