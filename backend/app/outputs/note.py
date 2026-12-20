"""Configurable Word/PDF IC note; recommendation cells are human-only blanks."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from html import escape
from pathlib import Path

import yaml
from docx import Document
from docx.document import Document as WordDocument
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from app.outputs.reproducible import normalise_ooxml

MAX_CELL_CHARS = 1500
PLACEHOLDER = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_.]*)\s*\}\}")
BADGES = {
    "FACT",
    "CALC",
    "AI DRAFT",
    "VERIFIED FACT",
    "SYSTEM CALCULATION",
    "AI NARRATIVE",
    "REVIEWER JUDGEMENT",
}


@dataclass(frozen=True)
class Claim:
    key: str
    text: str
    badge: str
    file_name: str
    pdf_page_index: int
    printed_page: str
    evidence_id: str
    numeric_value: Decimal | None = None
    metric_id: str | None = None
    applicable: bool = True
    block_ids: tuple[str, ...] = ()
    extra: tuple[Claim, ...] = ()

    def __post_init__(self) -> None:
        if self.badge not in BADGES:
            raise ValueError("Invalid claim badge")
        if not self.file_name or not self.evidence_id or self.pdf_page_index < 0:
            raise ValueError("Claim citation required")
        if self.numeric_value is not None and (
            not isinstance(self.numeric_value, Decimal) or not self.numeric_value.is_finite()
        ):
            raise TypeError("Claim number must be finite Decimal")


UNAVAILABLE_KINDS = {
    "NOT_IN_PUBLIC_DOCUMENTS": "Not available in the public offer documents",
    "REVIEWER_INPUT": "Reviewer input required",
}


@dataclass(frozen=True)
class Unavailable:
    """A stated reason why a placeholder has no cited content. It is never a value."""

    key: str
    kind: str
    reason: str

    def __post_init__(self) -> None:
        if self.kind not in UNAVAILABLE_KINDS:
            raise ValueError("Unknown unavailable kind")
        if not self.key or not self.reason.strip():
            raise ValueError("Unavailable entry needs a key and a reason")


@dataclass(frozen=True)
class Section:
    title: str
    blocks: tuple[str, ...]
    table: tuple[tuple[str, str], ...] = ()
    human_fields: tuple[str, ...] = ()


@dataclass(frozen=True)
class NoteTemplate:
    version: str
    board: str
    sections: tuple[Section, ...]


@dataclass(frozen=True)
class NoteBuild:
    document: WordDocument
    template_version: str
    numeric_claims: Mapping[str, Decimal]
    rendered_sections: tuple[tuple[str, tuple[str, ...], tuple[tuple[str, str], ...]], ...]
    draft_watermark: str = ""
    built_from_state_hash: str = ""
    section_coverage_percent: Decimal = Decimal(0)
    section_coverage_with_reason_percent: Decimal = Decimal(0)
    section_status: tuple[tuple[str, str], ...] = ()


def load_template(path: Path) -> NoteTemplate:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or raw.get("board") not in {"MAINBOARD", "SME"}:
        raise ValueError("Invalid note template")
    sections: list[Section] = []
    for item in raw["sections"]:
        title = str(item["title"])
        blocks = tuple(str(block) for block in item.get("blocks", ()))
        human_fields = tuple(str(field) for field in item.get("human_fields", ()))
        if title == "Recommendation Fields" and (blocks or item.get("table")):
            raise ValueError("Recommendation fields must remain blank")
        table = tuple((str(row["label"]), str(row["key"])) for row in item.get("table", ()))
        sections.append(Section(title, blocks, table, human_fields))
    return NoteTemplate(str(raw["version"]), str(raw["board"]), tuple(sections))


def _render_unavailable(entry: Unavailable) -> str:
    return f"[REVIEWER JUDGEMENT] [N/A] {UNAVAILABLE_KINDS[entry.kind]}: {entry.reason.strip()}"


def _render_claim(
    claim: Claim | None,
    unavailable: Unavailable | None = None,
    *,
    show_type: bool = False,
) -> str:
    if claim is None:
        if unavailable is not None:
            rendered = _render_unavailable(unavailable)
        else:
            rendered = "[REVIEWER JUDGEMENT] [N/A] Not available"
        return f"{rendered} [Reviewer]" if show_type else rendered
    if not claim.applicable:
        rendered = "[REVIEWER JUDGEMENT] Not applicable"
        return f"{rendered} [Reviewer]" if show_type else rendered
    body = claim.text.replace(
        "{value}",
        (str(claim.numeric_value) if claim.numeric_value is not None else "Not available"),
    )
    sentences = re.split(r"(?<=[.!?])\s+", body.strip())
    citation = (
        f"{claim.file_name}, PDF page {claim.pdf_page_index}, "
        f"printed {claim.printed_page}; {claim.evidence_id}"
    )
    labels = {
        "FACT": "VERIFIED FACT",
        "CALC": "SYSTEM CALCULATION",
        "AI DRAFT": "AI NARRATIVE",
    }
    label = labels.get(claim.badge, claim.badge)
    own = " ".join(f"[{label}] {sentence} ({citation})" for sentence in sentences if sentence)
    if show_type:
        field_type = (
            "Fact"
            if claim.badge in {"FACT", "VERIFIED FACT"}
            else (
                "Calculated"
                if claim.badge in {"CALC", "SYSTEM CALCULATION"}
                else "AI-draft" if claim.badge in {"AI DRAFT", "AI NARRATIVE"} else "Reviewer"
            )
        )
        own += f" [{field_type}]"
    return (
        " ".join([own, *(_render_claim(item, show_type=show_type) for item in claim.extra)])
        if claim.extra
        else own
    )


_CITATION = re.compile(r" \(.*?, PDF page \d+, printed [^;()]*; [^()]*\)")


def strip_citations(text: str) -> str:
    """The rendered text without its source citations (file and clause names are not prose)."""
    return _CITATION.sub("", text)


def render_placeholder(
    template: str,
    claims: Mapping[str, Claim],
    unavailable: Mapping[str, Unavailable] | None = None,
    *,
    show_types: bool = False,
) -> str:
    reasons = unavailable or {}
    rendered = PLACEHOLDER.sub(
        lambda match: _render_claim(
            claims.get(match.group(1)), reasons.get(match.group(1)), show_type=show_types
        ),
        template,
    )
    if "{{" in rendered or "}}" in rendered:
        raise ValueError("Unclosed placeholder")
    return rendered


def _xml_safe(text: str) -> str:
    """Remove characters forbidden by the XML format used inside a Word file."""
    return "".join(
        char
        for char in text
        if char in "\t\n\r"
        or 0x20 <= ord(char) <= 0xD7FF
        or 0xE000 <= ord(char) <= 0xFFFD
        or 0x10000 <= ord(char) <= 0x10FFFF
    )


def build_note(
    template: NoteTemplate,
    claims: Mapping[str, Claim],
    *,
    draft_watermark: str = "",
    built_from_state_hash: str = "",
    unavailable: Mapping[str, Unavailable] | None = None,
) -> NoteBuild:
    reasons = unavailable or {}
    document = Document()
    if built_from_state_hash:
        document.core_properties.keywords = _xml_safe(built_from_state_hash)
    if draft_watermark:
        document.add_paragraph(_xml_safe(draft_watermark))
    numeric_claims: dict[str, Decimal] = {}
    used_keys: set[str] = set()
    rendered: list[tuple[str, tuple[str, ...], tuple[tuple[str, str], ...]]] = []
    filled_sections = 0
    reason_sections = 0
    status: list[tuple[str, str]] = []
    for section in template.sections:
        document.add_heading(_xml_safe(section.title), level=1)
        blocks: list[str] = []
        rows: list[tuple[str, str]] = []
        for block in section.blocks:
            used_keys.update(PLACEHOLDER.findall(block))
            text = _xml_safe(render_placeholder(block, claims, reasons, show_types=True))
            document.add_paragraph(text)
            blocks.append(text)
        if section.table:
            table = document.add_table(rows=0, cols=2)
            for label, key in section.table:
                used_keys.add(key)
                value = _xml_safe(_render_claim(claims.get(key), reasons.get(key), show_type=True))
                cells = table.add_row().cells
                cells[0].text, cells[1].text = _xml_safe(label), value
                rows.append((_xml_safe(label), value))
        if section.human_fields:
            table = document.add_table(rows=0, cols=2)
            for label in section.human_fields:
                cells = table.add_row().cells
                typed_label = _xml_safe(f"[Reviewer] {label}")
                cells[0].text, cells[1].text = typed_label, ""
                rows.append((typed_label, ""))
        section_keys = set(PLACEHOLDER.findall(" ".join(section.blocks))) | {
            key for _, key in section.table
        }
        if any(key in claims for key in section_keys):
            filled_sections += 1
            status.append((section.title, "POPULATED"))
        elif any(key in reasons for key in section_keys):
            reason_sections += 1
            status.append((section.title, "REASON"))
        else:
            status.append((section.title, "EMPTY"))
        rendered.append((section.title, tuple(blocks), tuple(rows)))
    coverage = (
        Decimal(filled_sections) / Decimal(len(template.sections)) * Decimal(100)
        if template.sections
        else Decimal(0)
    )
    with_reason = (
        Decimal(filled_sections + reason_sections) / Decimal(len(template.sections)) * Decimal(100)
        if template.sections
        else Decimal(0)
    )
    document.add_paragraph(
        f"[SYSTEM CALCULATION] Section coverage: {coverage.quantize(Decimal('0.1'))}%"
    )
    if reason_sections:
        document.add_paragraph(
            "[SYSTEM CALCULATION] Sections populated or stated unavailable with reason: "
            f"{with_reason.quantize(Decimal('0.1'))}%"
        )
    for key in used_keys:
        claim = claims.get(key)
        if claim is None:
            continue
        if claim.metric_id and claim.numeric_value is not None:
            numeric_claims[claim.metric_id] = claim.numeric_value
    return NoteBuild(
        document,
        template.version,
        numeric_claims,
        tuple(rendered),
        draft_watermark,
        built_from_state_hash,
        coverage,
        with_reason,
        tuple(status),
    )


def save_docx(note: NoteBuild, path: Path) -> None:
    if path.suffix.lower() != ".docx":
        raise ValueError("Word path must end in .docx")
    path.parent.mkdir(parents=True, exist_ok=True)
    note.document.save(str(path))
    normalise_ooxml(path)


def save_pdf(note: NoteBuild, path: Path) -> None:
    if path.suffix.lower() != ".pdf":
        raise ValueError("PDF path must end in .pdf")
    path.parent.mkdir(parents=True, exist_ok=True)
    styles = getSampleStyleSheet()
    story: list[object] = []
    if note.draft_watermark:
        story.append(Paragraph(escape(note.draft_watermark), styles["Heading2"]))
    for title, blocks, rows in note.rendered_sections:
        story.append(Paragraph(escape(title), styles["Heading1"]))
        for block in blocks:
            story.append(Paragraph(escape(block), styles["BodyText"]))
            story.append(Spacer(1, 8))
        short = [(label, value) for label, value in rows if len(value) <= MAX_CELL_CHARS]
        for label, value in rows:
            if len(value) > MAX_CELL_CHARS:  # a cell taller than a page cannot be laid out
                story.append(Paragraph(f"<b>{escape(label)}</b>", styles["BodyText"]))
                story.append(Paragraph(escape(value), styles["BodyText"]))
                story.append(Spacer(1, 8))
        if short:
            story.append(
                Table(
                    [
                        [
                            Paragraph(escape(label), styles["BodyText"]),
                            Paragraph(escape(value), styles["BodyText"]),
                        ]
                        for label, value in short
                    ]
                )
            )
    SimpleDocTemplate(
        str(path),
        pagesize=A4,
        subject=note.built_from_state_hash,
        pageCompression=0,
        invariant=1,
    ).build(story)
