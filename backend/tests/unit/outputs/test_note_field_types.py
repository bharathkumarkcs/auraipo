"""Every rendered SYNTHETIC Word field has a visible source type."""

from pathlib import Path

from app.outputs.note import Claim, NoteTemplate, Section, build_note, save_docx
from docx import Document


def _claim(key: str, badge: str) -> Claim:
    return Claim(key, "SYNTHETIC value.", badge, "SYNTHETIC.pdf", 0, "1", key)


def test_word_field_types_and_blank_recommendation(tmp_path: Path) -> None:
    template = NoteTemplate(
        "SYNTHETIC",
        "MAINBOARD",
        (
            Section("Facts", ("{{fact}}", "{{calc}}", "{{draft}}", "{{missing}}")),
            Section("Human", (), human_fields=("Reviewer view",)),
            Section("Recommendation Fields", (), human_fields=("Decision",)),
        ),
    )
    claims = {
        "fact": _claim("fact", "FACT"),
        "calc": _claim("calc", "CALC"),
        "draft": _claim("draft", "AI DRAFT"),
    }
    note = build_note(template, claims)
    body = "\n".join(paragraph.text for paragraph in note.document.paragraphs)
    assert "[Fact]" in body
    assert "[Calculated]" in body
    assert "[AI-draft]" in body
    assert "[Reviewer]" in body
    assert note.document.tables[-1].rows[0].cells[0].text.startswith("[Reviewer]")
    assert note.document.tables[-1].rows[0].cells[1].text == ""
    path = tmp_path / "SYNTHETIC-note.docx"
    save_docx(note, path)
    saved = Document(path)
    saved_text = "\n".join(paragraph.text for paragraph in saved.paragraphs)
    assert all(
        label in saved_text for label in ("[Fact]", "[Calculated]", "[AI-draft]", "[Reviewer]")
    )
    assert saved.tables[-1].rows[0].cells[1].text == ""


def test_control_characters_in_extracted_claim_do_not_crash_word(tmp_path: Path) -> None:
    template = NoteTemplate("SYNTHETIC", "MAINBOARD", (Section("Fact", ("{{fact}}",)),))
    claim = Claim("fact", "SYNTHETIC\x00 text\x1f remains.", "FACT", "SYNTHETIC.pdf", 0, "1", "e1")
    note = build_note(template, {"fact": claim})
    path = tmp_path / "SYNTHETIC-control.docx"
    save_docx(note, path)
    text = "\n".join(paragraph.text for paragraph in Document(path).paragraphs)
    assert "SYNTHETIC text remains." in text
    assert "\x00" not in text and "\x1f" not in text
