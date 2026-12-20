"""Sections that carry a stated reason are counted apart from sections with cited content."""

from decimal import Decimal
from pathlib import Path

import pytest
from app.outputs.note import Claim, Unavailable, build_note, load_template

ROOT = Path(__file__).parents[4]


def _claim(key: str, text: str = "Synthetic value.", **kwargs: object) -> Claim:
    return Claim(key, text, "FACT", "SYNTHETIC.rhp.pdf", 3, "4", f"ev-{key}", **kwargs)  # type: ignore[arg-type]


def test_unavailable_requires_a_known_kind_and_a_reason() -> None:
    with pytest.raises(ValueError):
        Unavailable("proposal", "SOMETHING_ELSE", "reason")
    with pytest.raises(ValueError):
        Unavailable("proposal", "REVIEWER_INPUT", "  ")


def test_extra_claims_render_with_their_own_citation() -> None:
    template = load_template(ROOT / "templates/ic_note_mainboard.yaml")
    primary = Claim(
        "issue_details",
        "First fact.",
        "FACT",
        "SYNTHETIC.rhp.pdf",
        1,
        "2",
        "ev-a",
        extra=(Claim("x", "Second fact.", "FACT", "SYNTHETIC.rhp.pdf", 7, "8", "ev-b"),),
    )
    note = build_note(template, {"issue_details": primary})
    text = "\n".join(p.text for p in note.document.paragraphs)
    assert "First fact. (SYNTHETIC.rhp.pdf, PDF page 1, printed 2; ev-a)" in text
    assert "Second fact. (SYNTHETIC.rhp.pdf, PDF page 7, printed 8; ev-b)" in text


def test_reason_sections_are_counted_apart_from_cited_sections() -> None:
    template = load_template(ROOT / "templates/ic_note_mainboard.yaml")
    claims = {"executive_summary": _claim("executive_summary")}
    reasons = {
        "proposal": Unavailable(
            "proposal", "REVIEWER_INPUT", "Proposed amount is not in any document"
        ),
        "current_exposure": Unavailable(
            "current_exposure", "NOT_IN_PUBLIC_DOCUMENTS", "Bank exposure is internal"
        ),
    }
    note = build_note(template, claims, unavailable=reasons)
    total = Decimal(len(template.sections))
    assert note.section_coverage_percent == Decimal(1) / total * 100
    assert note.section_coverage_with_reason_percent == Decimal(3) / total * 100
    status = dict(note.section_status)
    assert status["Proposal"] == "REASON"
    assert status["Executive Summary"] == "POPULATED"
    assert status["Promoter Background"] == "EMPTY"
    text = "\n".join(p.text for p in note.document.paragraphs)
    assert "Reviewer input required: Proposed amount is not in any document" in text
    assert "Not available in the public offer documents: Bank exposure is internal" in text


def test_a_claim_wins_over_a_reason_for_the_same_key() -> None:
    template = load_template(ROOT / "templates/ic_note_mainboard.yaml")
    note = build_note(
        template,
        {"proposal": _claim("proposal")},
        unavailable={"proposal": Unavailable("proposal", "REVIEWER_INPUT", "x reason")},
    )
    assert dict(note.section_status)["Proposal"] == "POPULATED"
    text = "\n".join(p.text for p in note.document.paragraphs)
    assert "x reason" not in text


def test_without_reasons_the_existing_coverage_line_is_unchanged() -> None:
    template = load_template(ROOT / "templates/ic_note_mainboard.yaml")
    note = build_note(template, {"executive_summary": _claim("executive_summary")})
    texts = [p.text for p in note.document.paragraphs]
    assert not any("stated unavailable with reason" in t for t in texts)
    assert note.section_coverage_with_reason_percent == note.section_coverage_percent
