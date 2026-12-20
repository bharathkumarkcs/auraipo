"""T-OUT-11..20: synthetic Word/PDF note and human-only fields."""

from decimal import Decimal
from pathlib import Path

import pytest
from app.outputs.note import (
    Claim,
    NoteTemplate,
    Section,
    build_note,
    load_template,
    render_placeholder,
    save_docx,
    save_pdf,
)
from docx import Document


def template() -> NoteTemplate:
    return load_template(Path(__file__).parents[4] / "templates/ic_note_mainboard.yaml")


def claims() -> dict[str, Claim]:
    return {
        "executive_summary": Claim(
            "executive_summary",
            "SYNTHETIC issuer overview.",
            "FACT",
            "SYNTHETIC.rhp.pdf",
            2,
            "1",
            "e1",
        ),
        "market_cap": Claim(
            "market_cap",
            "Market capitalisation is {value} INR.",
            "CALC",
            "SYNTHETIC.rhp.pdf",
            140,
            "128",
            "m1",
            Decimal("40097470000"),
            "market_cap",
        ),
        "risks": Claim(
            "risks",
            "SYNTHETIC risk text.",
            "AI DRAFT",
            "SYNTHETIC.rhp.pdf",
            300,
            "288",
            "e2",
        ),
    }


def test_t_out_11_all_required_sections() -> None:
    note = build_note(template(), claims())
    headings = [
        p.text
        for p in note.document.paragraphs
        if p.style is not None and p.style.name.startswith("Heading")
    ]
    assert headings == [section.title for section in template().sections]
    assert len(headings) == len(template().sections)


def test_t_out_12_fact_badge_and_citation() -> None:
    text = "\n".join(p.text for p in build_note(template(), claims()).document.paragraphs)
    assert "[VERIFIED FACT] SYNTHETIC issuer overview." in text
    assert "SYNTHETIC.rhp.pdf, PDF page 2, printed 1" in text


def test_t_out_13_calc_badge_and_exact_number() -> None:
    note = build_note(template(), claims())
    text = "\n".join(p.text for p in note.document.paragraphs)
    assert "[SYSTEM CALCULATION] Market capitalisation is 40097470000 INR." in text
    assert note.numeric_claims["market_cap"] == Decimal("40097470000")


def test_t_out_14_ai_draft_badge() -> None:
    text = "\n".join(p.text for p in build_note(template(), claims()).document.paragraphs)
    assert "[AI NARRATIVE] SYNTHETIC risk text." in text


def test_t_out_15_missing_is_not_available() -> None:
    text = "\n".join(p.text for p in build_note(template(), claims()).document.paragraphs)
    assert "[N/A] Not available" in text


def test_t_out_16_recommendation_cells_blank() -> None:
    note = build_note(template(), claims())
    human = note.document.tables[-1]
    assert len(human.rows) >= 2
    assert all(row.cells[1].text == "" for row in human.rows)


def test_t_out_17_valuation_table_has_badged_value() -> None:
    note = build_note(template(), claims())
    assert any(
        "[SYSTEM CALCULATION]" in cell.text
        for table in note.document.tables
        for row in table.rows
        for cell in row.cells
    )


def test_t_out_18_docx_saved(tmp_path: Path) -> None:
    path = tmp_path / "note.docx"
    save_docx(build_note(template(), claims()), path)
    assert any(p.text == "Executive Summary" for p in Document(str(path)).paragraphs)


def test_t_out_19_pdf_saved(tmp_path: Path) -> None:
    path = tmp_path / "note.pdf"
    save_pdf(build_note(template(), claims()), path)
    assert path.read_bytes().startswith(b"%PDF")


def test_t_out_20_placeholder_missing_and_template_version() -> None:
    assert template().version == "4"
    assert render_placeholder("{{absent}}", {}) == "[REVIEWER JUDGEMENT] [N/A] Not available"
    with pytest.raises(ValueError, match="placeholder"):
        render_placeholder("{{not closed", {})


def test_pdf_with_a_cell_taller_than_a_page_still_builds(tmp_path: Path) -> None:
    long_text = " ".join(["word"] * 4000)
    tpl = NoteTemplate("1", "MAINBOARD", (Section("Big", (), (("Row", "big"),)),))
    big = Claim("big", long_text, "FACT", "file", 1, "1", "ev-1")
    path = tmp_path / "note.pdf"
    save_pdf(build_note(tpl, {"big": big}), path)
    assert path.read_bytes().startswith(b"%PDF")


def test_a_blank_reviewer_row_does_not_count_a_section_as_filled() -> None:
    tpl = NoteTemplate(
        "1",
        "MAINBOARD",
        (
            Section("Risks", ("{{risks}}",), human_fields=("Reviewer to write",)),
            Section("Recommendation Fields", (), human_fields=("Decision",)),
        ),
    )
    assert build_note(tpl, {}).section_coverage_percent == Decimal(0)
    risks = Claim("risks", "SYNTHETIC risk text.", "AI DRAFT", "f", 1, "1", "ev-1")
    assert build_note(tpl, {"risks": risks}).section_coverage_percent == Decimal(50)


def test_citations_are_not_part_of_the_prose_that_is_checked() -> None:
    from app.outputs.note import strip_citations

    claim = Claim("k", "Result: PASS.", "CALC", "Policy p.40, Rating (OCR)", 0, "pack", "ev-1")
    rendered = render_placeholder("{{k}}", {"k": claim})
    assert "Rating" in rendered
    assert strip_citations(rendered) == "[SYSTEM CALCULATION] Result: PASS."
    bad = Claim("k", "We recommend a buy.", "CALC", "Policy p.40", 0, "pack", "ev-1")
    assert "recommend" in strip_citations(render_placeholder("{{k}}", {"k": bad}))
