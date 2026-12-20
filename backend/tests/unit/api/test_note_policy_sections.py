"""IC note rows for policy tests, limits, proposal and exposure. SYNTHETIC figures only."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.api.note_policy_sections import PolicyRow, policy_note_rows
from app.outputs.note import Claim
from app.outputs.numeric_guard import validate_sentence

CRORE = Decimal(10_000_000)


def _limit(**over: str) -> dict[str, str]:
    base = {
        "base": str(1000 * CRORE),
        "pct": "15",
        "limit_amount": str(150 * CRORE),
        "used": str(100 * CRORE),
        "headroom_before": str(50 * CRORE),
        "proposed": str(20 * CRORE),
        "headroom_after": str(30 * CRORE),
        "utilisation_pct_after": "80",
    }
    return {**base, **over}


def _rows() -> list[PolicyRow]:
    return [
        PolicyRow("BANK.RATING.001", "Policy p.40, Rating", "PASS", "OK", {}),
        PolicyRow(
            "BANK.LIMIT.INTERNAL_IPO.001",
            "Policy p.40, Internal",
            "PASS",
            "OK",
            {"limit": _limit()},
        ),  # fmt: skip
        PolicyRow(
            "BANK.LIMIT.REG_SINGLE_ENTITY.001",
            "Policy p.39, Regulatory",
            "PASS",
            "OK",
            {"limit": _limit(pct="10")},
        ),  # fmt: skip
        PolicyRow(
            "BANK.PROFITABILITY.001",
            "Policy p.40, Other",
            "MANUAL_REVIEW",
            "POLICY_CONFLICT",
            {
                "alternatives": [
                    {"label": "reading A", "verdict": "PASS"},
                    {"label": "reading B", "verdict": "FAIL"},
                ]
            },
        ),
    ]


@pytest.mark.unit
def test_rows_are_split_into_guidelines_limits_and_regulatory_limits() -> None:
    out = policy_note_rows(_rows(), "run-1", {})
    assert [label for label, _ in out.guidelines] == ["Rating", "Profitability"]
    assert [label for label, _ in out.limits] == ["Limit Internal IPO"]
    assert [label for label, _ in out.regulatory] == ["Limit Reg Single Entity"]


@pytest.mark.unit
def test_every_claim_passes_the_numeric_guard_with_its_blocks() -> None:
    out = policy_note_rows(_rows(), "run-1", {"bank.proposed_application_rs": str(20 * CRORE)})
    assert out.claims
    for key, claim in out.claims.items():
        assert isinstance(claim, Claim)
        text = claim.text
        validate_sentence(text, out.blocks, claim.block_ids)
        assert claim.file_name and claim.evidence_id.startswith("compliance:run-1"), key


@pytest.mark.unit
def test_limit_row_shows_limit_used_headroom_and_clause_in_the_citation() -> None:
    out = policy_note_rows(_rows(), "run-1", {})
    claim = out.claims[next(k for lbl, k in out.limits if lbl == "Limit Internal IPO")]
    assert "150.00 crore" in claim.text and "30.00 crore" in claim.text
    assert claim.file_name == "Policy p.40, Internal"
    assert Decimal("150.00") in {b.value for b in out.blocks.values()}


@pytest.mark.unit
def test_conflict_row_names_both_readings_and_gives_no_verdict_of_its_own() -> None:
    out = policy_note_rows(_rows(), "run-1", {})
    claim = out.claims[next(k for lbl, k in out.guidelines if lbl == "Profitability")]
    assert "First reading gives PASS" in claim.text and "Second reading gives FAIL" in claim.text
    assert "reading A" in claim.file_name and "reading B" in claim.file_name
    assert "manual review" in claim.text.lower()


@pytest.mark.unit
def test_proposal_and_exposure_rows_come_from_bank_figures() -> None:
    figures = {
        "bank.proposed_application_rs": str(25 * CRORE),
        "bank.existing_equity_exposure_rs": str(300 * CRORE),
    }
    out = policy_note_rows([], "run-1", figures)
    assert [label for label, _ in out.proposal][0].startswith("Proposed")
    assert out.proposal and out.exposure
    for _, key in (*out.proposal, *out.exposure):
        validate_sentence(out.claims[key].text, out.blocks, out.claims[key].block_ids)


@pytest.mark.unit
def test_no_rows_and_no_figures_give_empty_sections() -> None:
    out = policy_note_rows([], "run-1", {})
    assert not (out.guidelines or out.limits or out.regulatory or out.proposal or out.exposure)


@pytest.mark.unit
def test_deviation_names_failed_checks_and_never_a_view() -> None:
    rows = [PolicyRow("BANK.RATING.001", "c", "FAIL", "BELOW_THRESHOLD", {}),
            PolicyRow("BANK.LISTING.001", "c", "PASS", "OK", {})]  # fmt: skip
    out = policy_note_rows(rows, "run-1", {})
    text = out.claims["policy_deviation"].text
    assert "Rating" in text and "Listing" not in text
    clean = policy_note_rows(rows[1:], "run-1", {}).claims["policy_deviation"].text
    assert clean.startswith("No check failed")


@pytest.mark.unit
def test_template_tables_are_replaced_by_the_rows() -> None:
    from app.api.note_policy_sections import with_policy_rows
    from app.outputs.note import NoteTemplate, Section

    template = NoteTemplate("1", "MAINBOARD", (
        Section("Policy Guidelines", (), (("Policy tests", "policy_guidelines"),
                                          ("Deviation", "policy_deviation"))),
        Section("Limits Table", (), (("Applicable limits", "limits_summary"),)),
        Section("Strengths", ("{{strengths}}",)),
    ))  # fmt: skip
    out = policy_note_rows(_rows(), "run-1", {})
    new = with_policy_rows(template, out)
    assert [lbl for lbl, _ in new.sections[0].table] == [
        "Rating",
        "Profitability",
        "Deviation",
    ]
    assert [lbl for lbl, _ in new.sections[1].table] == ["Limit Internal IPO"]
    assert new.sections[2] == template.sections[2]
    empty = with_policy_rows(template, policy_note_rows([], "run-1", {}))
    assert empty.sections[1] == template.sections[1]


@pytest.mark.unit
def test_regulatory_and_public_regulation_rules_go_to_regulatory_limits() -> None:
    rows = [
        PolicyRow("IPO.REGULATORY.CME_TOTAL.001", "Pack", "NOT_YET_TESTABLE", "X", {}),
        PolicyRow("PUB.SCRR.MIN_PUBLIC_OFFER.FLOOR.001", "Pack", "PASS", "OK", {}),
        PolicyRow("IPO.RATING.001", "Pack", "PASS", "OK", {}),
    ]
    out = policy_note_rows(rows, "run-1", {})
    assert len(out.regulatory) == 2
    assert [label for label, _ in out.guidelines] == ["Rating"]
