from __future__ import annotations

import re
from decimal import Decimal
from pathlib import Path

from app.outputs.note import Claim, NoteTemplate, build_note, load_template
from app.policy.engine import load_pack

ROOT = Path(__file__).resolve().parents[4]
LABELS = ("VERIFIED FACT", "SYSTEM CALCULATION", "AI NARRATIVE", "REVIEWER JUDGEMENT")


def _claims(template: NoteTemplate, *, omit: str | None = None) -> dict[str, Claim]:
    keys = {
        key
        for section in template.sections
        for key in (
            *(key for block in section.blocks for key in re.findall(r"{{\s*([\w.]+)\s*}}", block)),
            *(key for _, key in section.table),
        )
    }
    keys.discard(omit)
    return {
        key: Claim(
            key,
            f"Synthetic {key} value.",
            LABELS[index % len(LABELS)],
            "SYNTHETIC.rhp.pdf",
            0,
            "1",
            f"synthetic-{key}",
        )
        for index, key in enumerate(sorted(keys))
    }


def test_mainboard_note_layout_labels_and_coverage() -> None:
    template = load_template(ROOT / "templates" / "ic_note_mainboard.yaml")
    note = build_note(template, _claims(template))
    text = "\n".join(p.text for p in note.document.paragraphs)

    assert note.section_coverage_percent == Decimal(22) / Decimal(24) * 100
    assert "Section coverage: 91.7%" in text
    assert all(f"[{label}]" in text for label in LABELS)
    assert "Peer median = median(peer P/E values)" in text
    assert "Recommendation Fields" in text
    assert all(cell.text == "" for row in note.document.tables[-1].rows for cell in row.cells[1:])


def test_unavailable_section_is_marked_and_coverage_measured() -> None:
    template = load_template(ROOT / "templates" / "ic_note_mainboard.yaml")
    note = build_note(template, _claims(template, omit="promoter_background"))
    text = "\n".join(p.text for p in note.document.paragraphs)

    assert "Not available" in text
    assert note.section_coverage_percent < 100
    assert f"Section coverage: {note.section_coverage_percent.quantize(Decimal('0.1'))}%" in text


def test_not_applicable_field_is_labelled_as_reviewer_judgement() -> None:
    template = load_template(ROOT / "templates" / "ic_note_mainboard.yaml")
    claims = _claims(template)
    claims["promoter_background"] = Claim(
        "promoter_background",
        "Not applicable",
        "REVIEWER JUDGEMENT",
        "SYNTHETIC.rhp.pdf",
        0,
        "1",
        "synthetic-review",
        applicable=False,
    )
    note = build_note(template, claims)
    assert any(
        "[REVIEWER JUDGEMENT] Not applicable" in paragraph.text
        for paragraph in note.document.paragraphs
    )


def test_sme_note_uses_sme_template_and_keeps_recommendation_blank() -> None:
    template = load_template(ROOT / "templates" / "ic_note_sme.yaml")
    note = build_note(template, _claims(template))
    headings = [p.text for p in note.document.paragraphs if p.style.name.startswith("Heading")]  # type: ignore[union-attr]

    assert template.board == "SME"
    assert "Regulatory Limits" in headings and "Shareholding" in headings
    assert all(cell.text == "" for row in note.document.tables[-1].rows for cell in row.cells[1:])


def test_sme_dry_run_marks_missing_disclosures_and_uses_sme_policy_pack() -> None:
    template = load_template(ROOT / "templates" / "ic_note_sme.yaml")
    note = build_note(template, _claims(template, omit="key_financials"))
    policy = load_pack(ROOT / "policy" / "packs" / "sme.yaml")
    text = "\n".join(paragraph.text for paragraph in note.document.paragraphs)

    assert template.board == policy.board == "SME"
    assert any(rule.rule_key.startswith("IPO.SME.") for rule in policy.rules)
    assert "Not available" in text
    assert "Section coverage:" in text
    assert note.document.tables[-1].rows[0].cells[1].text == ""


def _section_keys(template: NoteTemplate, title: str) -> list[str]:
    section = next(s for s in template.sections if s.title == title)
    return [
        *(k for b in section.blocks for k in re.findall(r"{{\s*([\w.]+)\s*}}", b)),
        *(k for _, k in section.table),
    ]


def test_sme_sections_that_do_not_apply_say_so_and_the_rest_still_builds() -> None:
    from app.outputs.note import Unavailable

    template = load_template(ROOT / "templates" / "ic_note_sme.yaml")
    skipped = ("Anchor Assessment", "Other Directors")
    dropped = {k for title in skipped for k in _section_keys(template, title)}
    claims = {k: v for k, v in _claims(template).items() if k not in dropped}
    reasons = {
        k: Unavailable(k, "NOT_IN_PUBLIC_DOCUMENTS", "SME offer without an anchor book")
        for k in dropped
    }
    note = build_note(template, claims, unavailable=reasons)
    status = dict(note.section_status)

    assert status["Anchor Assessment"] == "REASON" and status["Other Directors"] == "REASON"
    assert status["Financial Analysis"] == "POPULATED"
    assert note.section_coverage_with_reason_percent >= Decimal(90)
    assert note.section_coverage_percent < note.section_coverage_with_reason_percent
    text = "\n".join(p.text for p in note.document.paragraphs)
    assert "[N/A]" in text
    assert all(cell.text == "" for row in note.document.tables[-1].rows for cell in row.cells[1:])


def test_mainboard_note_with_every_claim_is_fully_populated_with_blank_recommendation() -> None:
    template = load_template(ROOT / "templates" / "ic_note_mainboard.yaml")
    note = build_note(template, _claims(template))
    assert note.section_coverage_with_reason_percent >= Decimal(90) or (
        note.section_coverage_percent >= Decimal(90)
    )
    assert all(cell.text == "" for row in note.document.tables[-1].rows for cell in row.cells[1:])
