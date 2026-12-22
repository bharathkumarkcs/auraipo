"""The memo-style IC note: formatting, layout, blank decision fields and AI-draft checks.

All values are SYNTHETIC test inputs, not figures from any real offer document.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from app.outputs.ic_note import (
    AiDraft,
    PolicyInputs,
    crore,
    indian,
    numbers_in_note,
    period_label,
)
from app.outputs.ic_note_ai import note_ai_enabled, parse_draft
from app.outputs.ic_note_render import save_ic_docx, save_ic_pdf
from app.outputs.ic_note_sections import build_ic_note
from docx import Document


@dataclass(frozen=True)
class Rec:
    field_key: str
    value_decimal: Decimal | None = None
    value_text: str | None = None
    period_key: str = "STATIC"
    unit_canonical: str = "INR"
    file_name: str = "synthetic_offer.pdf"
    pdf_page_index: int = 3
    printed_page_label: str = "0"
    state: str = "ACCEPTED"


def _records() -> list[Rec]:
    fy, fy0, stub = "FULL_YEAR:2026-03-31", "FULL_YEAR:2025-03-31", "STUB:2026-06-30"
    return [
        Rec("issuer.legal_name", value_text="Synthetic Widgets Limited"),
        Rec("issue.price_band_floor", Decimal("95")),
        Rec("issue.price_band_cap", Decimal("100")),
        Rec("issue.lot_size", Decimal("150")),
        Rec("issue.post_offer_shares", Decimal("50000000")),
        Rec("issue.ofs_shares", Decimal("10000000")),
        Rec("issue.fresh_issue_amount", Decimal("0")),
        Rec("anchor.total_amount", Decimal("1500000000")),
        Rec("anchor.top5_pct", Decimal("31.685824584506688")),
        Rec("anchor.investors", value_text=json.dumps([{"name": "FUND ONE", "shares": 9}])),
        Rec("fin.revenue_from_operations", Decimal("2000000000"), period_key=fy),
        Rec("fin.revenue_from_operations", Decimal("1800000000"), period_key=fy0),
        Rec("fin.revenue_from_operations", Decimal("400000000"), period_key=stub),
        Rec("fin.pat", Decimal("250000000"), period_key=fy),
        Rec("fin.pat", Decimal("-10000000"), period_key=stub),
        Rec("fin.eps_diluted", Decimal("5.00"), period_key=fy, unit_canonical="INR_PER_SHARE"),
        Rec("fin.net_worth", Decimal("1200000000"), period_key="POINT:2026-06-30"),
        Rec("fin.net_worth[2026-06-30]", Decimal("100"), unit_canonical="UNKNOWN"),
        Rec("rating.grade", value_text="A"),
        Rec("issue.qib_pct", Decimal("50"), state="PENDING"),
    ]


def _note(**kwargs: object):  # noqa: ANN202 - test helper
    return build_ic_note(
        _records(),
        metrics={"market_cap": Decimal("5000000000"), "pe_ratio": Decimal("20")},
        policy=PolicyInputs(),
        **kwargs,  # type: ignore[arg-type]
    )


def _all_text(note) -> str:  # noqa: ANN001 - test helper
    parts = [v for _, v in note.memo]
    for section in note.sections:
        parts.append(section.title)
        for block in section.blocks:
            parts.extend([block.text, block.caption, *block.items])
            parts.extend(c for row in block.rows for c in row)
    return "\n".join(parts)


def test_indian_grouping_and_crore() -> None:
    assert indian(Decimal("57282100")) == "5,72,82,100"
    assert indian(Decimal("-1234.5"), 2) == "-1,234.50"
    assert crore(Decimal("40097470000")) == "4,009.75"
    assert crore(None) == "—"


def test_period_labels_follow_indian_fiscal_year() -> None:
    assert period_label("FULL_YEAR:2026-03-31") == "FY26"
    assert period_label("STUB:2026-06-30") == "3M FY27"
    assert period_label("POINT:2026-06-30") == "Jun-26"


def test_note_shows_crore_multiples_and_no_ids_or_tags() -> None:
    text = _all_text(_note())
    assert "Initial public offer of Synthetic Widgets Limited" in text
    assert "market capitalisation is ₹500.00 crore" in text  # executive summary, in crore
    assert "500.00" in text and "20.00x" in text and "19.00x" in text  # P/E upper and lower band
    assert "31.69%" in text  # a percentage, rounded, never labelled as rupees
    assert "[VERIFIED FACT]" not in text and "[SYSTEM CALCULATION]" not in text
    assert "3M FY27" in text and "not annualised" in text
    assert "Offer for sale only" in text


def test_pending_and_bracket_keys_are_not_used() -> None:
    text = _all_text(_note())
    assert "QIB 50%" not in text  # the QIB share is still pending review
    assert "100.00" not in text.split("Net worth")[1][:40]  # bracket row ignored


def test_decision_fields_stay_blank_and_policy_says_not_run() -> None:
    note = _note()
    for title in ("Recommendation Fields", "Proposed By and Checked By"):
        decision = next(s for s in note.sections if s.title == title)
        assert all(value == "" for _, value in decision.blocks[0].rows)
    compliance = next(s for s in note.sections if s.title == "Compliance Status")
    assert "have not been run" in compliance.blocks[0].text
    limits = next(s for s in note.sections if s.title == "Limits Table")
    assert "after the policy checks are run" in limits.blocks[0].text


def test_sources_list_document_and_pdf_page_not_printed_zero() -> None:
    rows = _note().sources
    assert ("Company", "synthetic_offer.pdf", "3") in rows
    assert all(page != "0" for _, _, page in rows)


def test_ai_draft_fills_only_narrative_sections_and_is_marked() -> None:
    note = _note(ai_draft=AiDraft(overview="A company.", strengths=("Good.",), risks=("Bad.",)))
    marked = {s.title for s in note.sections if s.ai_draft}
    assert marked == {"Business Overview", "Strengths", "Risks"}
    strategies = next(s for s in note.sections if s.title == "Key Business Strategies")
    assert strategies.blocks[0].text == "To be written by the reviewer."


def test_sections_follow_the_template_order() -> None:
    titles = ("Header Block", "Executive Summary", "Issue Details", "Custom Section")
    note = build_ic_note(_records(), metrics={}, policy=PolicyInputs(), titles=titles)
    assert [s.title for s in note.sections] == [
        "Executive Summary",
        "Issue Details",
        "Custom Section",
    ]
    assert note.sections[-1].blocks[0].text.startswith("Not available")


def test_parse_draft_drops_invented_numbers_and_recommendations() -> None:
    note = _note()
    raw = json.dumps(
        {
            "overview": "The company makes widgets. Its revenue grew 999% last year.",
            "strengths": ["Widgets are well made.", "We recommend you subscribe."],
            "risks": ["The P/E is 20.00x at the upper band.", "Margins fell to 3.3%."],
        }
    )
    draft = parse_draft(raw, note, ["excerpt text"])
    assert draft is not None
    assert draft.overview == "The company makes widgets."
    assert draft.strengths == ("Widgets are well made.",)
    assert draft.risks == ("The P/E is 20.00x at the upper band.",)
    assert parse_draft("not json", note, []) is None
    assert "20.00" in numbers_in_note(note)


def test_note_ai_is_off_unless_switched_on() -> None:
    assert note_ai_enabled({}) is False
    assert note_ai_enabled({"AURA_NOTE_AI": "on"}) is True


def test_word_and_pdf_files_are_written(tmp_path: Path) -> None:
    note = _note(banner="Open conflicts remain")
    save_ic_docx(note, tmp_path / "note.docx")
    save_ic_pdf(note, tmp_path / "note.pdf")
    body = "\n".join(p.text for p in Document(str(tmp_path / "note.docx")).paragraphs)
    assert "Investment Committee Note" in body and "DRAFT: Open conflicts remain" in body
    assert (tmp_path / "note.pdf").read_bytes().startswith(b"%PDF")


def test_ai_sentences_that_judge_the_valuation_are_dropped() -> None:
    from app.outputs.ic_note_ai import _DECISION_WORDS

    assert _DECISION_WORDS.search("The P/E is at the higher end of the peer range.")
    assert _DECISION_WORDS.search("The issue looks expensive.")
    assert not _DECISION_WORDS.search("The company sells thermal cameras to defence forces.")
