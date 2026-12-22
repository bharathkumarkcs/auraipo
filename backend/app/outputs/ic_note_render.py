"""Render an IcNote as a tidy Word file and a matching PDF."""

# no-float-lint: layout-only  (page sizes and font points; no money here)

from __future__ import annotations

import re
from html import escape
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    KeepTogether,
    ListFlowable,
    ListItem,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.outputs.ic_note import AI_DRAFT_LABEL, Block, IcNote
from app.outputs.note import _xml_safe
from app.outputs.reproducible import normalise_ooxml

NAVY = RGBColor(0x1F, 0x3A, 0x5F)
GREY = RGBColor(0x59, 0x59, 0x59)
HEADER_FILL = "1F3A5F"
BAND_FILL = "EEF2F7"
FOOTER = (
    "Figures from the offer documents, calculated by the system. "
    "AI draft sections need a reviewer's check."
)


# ---------------------------------------------------------------- Word


def _shade(cell: object, fill: str) -> None:
    props = cell._tc.get_or_add_tcPr()  # type: ignore[attr-defined]
    shade = OxmlElement("w:shd")
    shade.set(qn("w:val"), "clear")
    shade.set(qn("w:color"), "auto")
    shade.set(qn("w:fill"), fill)
    props.append(shade)


def _cell_text(
    cell: object,
    text: str,
    *,
    bold: bool = False,
    white: bool = False,
    right: bool = False,
    size: float = 9.5,
) -> None:
    cell.text = ""  # type: ignore[attr-defined]
    para = cell.paragraphs[0]  # type: ignore[attr-defined]
    para.paragraph_format.space_after = Pt(0)
    if right:
        para.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    run = para.add_run(_xml_safe(text))
    run.bold = bold
    run.font.size = Pt(size)
    if white:
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)


def _caption(document: object, text: str) -> None:
    if not text:
        return
    para = document.add_paragraph()  # type: ignore[attr-defined]
    run = para.add_run(_xml_safe(text))
    run.italic = True
    run.font.size = Pt(8.5)
    run.font.color.rgb = GREY


def _word_block(document: object, block: Block) -> None:
    if block.kind == "para":
        document.add_paragraph(_xml_safe(block.text))  # type: ignore[attr-defined]
        return
    if block.kind == "bullets":
        if block.caption:
            head = document.add_paragraph()  # type: ignore[attr-defined]
            head.add_run(_xml_safe(block.caption)).bold = True
        for item in block.items:
            document.add_paragraph(_xml_safe(item), style="List Bullet")  # type: ignore[attr-defined]
        return
    if block.kind == "kv":
        table = document.add_table(rows=0, cols=2)  # type: ignore[attr-defined]
        table.style = "Table Grid"
        for index, (label, value) in enumerate(block.rows):
            cells = table.add_row().cells
            _cell_text(cells[0], label, bold=True)
            _cell_text(cells[1], value)
            _shade(cells[0], BAND_FILL)
            cells[0].width, cells[1].width = Cm(5.5), Cm(11.0)
            del index
        _caption(document, block.caption)
        document.add_paragraph()  # type: ignore[attr-defined]
        return
    table = document.add_table(rows=1, cols=len(block.header))  # type: ignore[attr-defined]
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    numeric = _numeric_columns(block)
    for position, (cell, text) in enumerate(zip(table.rows[0].cells, block.header, strict=True)):
        _cell_text(cell, text, bold=True, white=True, right=numeric[position])
        _shade(cell, HEADER_FILL)
    for row in block.rows:
        cells = table.add_row().cells
        for position, (cell, text) in enumerate(zip(cells, row, strict=False)):
            _cell_text(cell, text, bold=position == 0, right=numeric[position])
    _caption(document, block.caption)
    document.add_paragraph()  # type: ignore[attr-defined]


def save_ic_docx(note: IcNote, path: Path) -> None:
    if path.suffix.lower() != ".docx":
        raise ValueError("Word path must end in .docx")
    path.parent.mkdir(parents=True, exist_ok=True)
    document = Document()
    if note.state_hash:
        document.core_properties.keywords = _xml_safe(note.state_hash)
    section = document.sections[0]
    section.left_margin = section.right_margin = Cm(2.0)
    section.top_margin = section.bottom_margin = Cm(1.8)
    normal = document.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10.5)
    for level in (1, 2):
        style = document.styles[f"Heading {level}"]
        style.font.color.rgb = NAVY
        style.font.name = "Calibri"
    footer = section.footer.paragraphs[0]
    footer_run = footer.add_run(FOOTER)
    footer_run.font.size = Pt(7.5)
    footer_run.font.color.rgb = GREY

    title = document.add_paragraph()
    run = title.add_run(note.title)
    run.bold = True
    run.font.size = Pt(18)
    run.font.color.rgb = NAVY
    if note.banner:
        banner = document.add_paragraph()
        brun = banner.add_run(_xml_safe(f"DRAFT: {note.banner}"))
        brun.bold = True
        brun.font.size = Pt(9)
        brun.font.color.rgb = RGBColor(0xB0, 0x3A, 0x2E)
    memo = document.add_table(rows=0, cols=2)
    for label, value in note.memo:
        cells = memo.add_row().cells
        _cell_text(cells[0], label, bold=True, size=10.5)
        _cell_text(cells[1], value, size=10.5)
        cells[0].width, cells[1].width = Cm(2.5), Cm(14.0)
    document.add_paragraph()
    for part in note.sections:
        document.add_heading(_xml_safe(part.title), level=1)
        if part.ai_draft:
            _caption(document, AI_DRAFT_LABEL)
        for block in part.blocks:
            _word_block(document, block)
    if note.sources:
        document.add_heading("Annexure: where each figure comes from", level=1)
        _word_block(
            document,
            Block(
                "table",
                header=("Item", "Document", "PDF page"),
                rows=tuple(note.sources),
            ),
        )
    document.save(str(path))
    normalise_ooxml(path)


# ---------------------------------------------------------------- PDF


def _pdf_text(text: str) -> str:
    # The standard PDF fonts have no rupee sign; spell it as "Rs " so it never prints a box.
    return escape(text.replace("₹", "Rs ").replace("Rs )", "Rs)").replace("—", "-"))


def _styles() -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    navy = colors.HexColor("#1F3A5F")
    return {
        "title": ParagraphStyle(
            "t", parent=base["Title"], textColor=navy, alignment=0, fontSize=18
        ),
        "h1": ParagraphStyle("h", parent=base["Heading2"], textColor=navy, spaceBefore=10),
        "body": ParagraphStyle("b", parent=base["BodyText"], fontSize=9.5, leading=12.5),
        "cell": ParagraphStyle("c", parent=base["BodyText"], fontSize=8.5, leading=10.5),
        "cellr": ParagraphStyle(
            "cr", parent=base["BodyText"], fontSize=8.5, leading=10.5, alignment=2
        ),
        "small": ParagraphStyle(
            "s",
            parent=base["BodyText"],
            fontSize=7.5,
            leading=9,
            textColor=colors.HexColor("#595959"),
        ),
        "banner": ParagraphStyle(
            "w", parent=base["BodyText"], fontSize=9, textColor=colors.HexColor("#B03A2E")
        ),
    }


def _pdf_table(block: Block, styles: dict[str, ParagraphStyle], width: float) -> Table:
    grid = colors.HexColor("#C9D2DE")
    if block.kind == "kv":
        data = [
            [
                Paragraph(f"<b>{_pdf_text(a)}</b>", styles["cell"]),
                Paragraph(_pdf_text(b), styles["cell"]),
            ]
            for a, b in block.rows
        ]
        table = Table(data, colWidths=[width * 33 / 100, width * 67 / 100])
        table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 2 / 5, grid),
                    ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F7")),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        return table
    columns = len(block.header)
    numeric = _numeric_columns(block)
    first = width * (0.4 if columns > 2 else 0.55)
    # Text columns get twice the room of figure columns, so names and documents do not wrap.
    weights = [0.5 if numeric[i] else 1.0 for i in range(1, columns)]
    unit = (width - first) / max(sum(weights), 0.5)
    col_widths = [first, *(w * unit for w in weights)]
    head = [
        Paragraph(
            f"<b>{_pdf_text(h)}</b>",
            ParagraphStyle(
                "hw", parent=styles["cellr" if numeric[i] else "cell"], textColor=colors.white
            ),
        )
        for i, h in enumerate(block.header)
    ]
    body = [
        [
            Paragraph(_pdf_text(c), styles["cellr" if numeric[i] else "cell"])
            for i, c in enumerate(row)
        ]
        for row in block.rows
    ]
    table = Table([head, *body], colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 2 / 5, grid),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F8FB")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return table


# A cell that is only a figure (1,234.56 / -3.20 / 28.85% / 78.83x / Rs 2), so it right-aligns.
_NUMBER = re.compile(r"(Rs\s?|₹)?[-+]?[\d,]+(\.\d+)?\s?(%|x|crore)?|—|-")


def _numeric_columns(block: Block) -> list[bool]:
    columns = len(block.header)
    return [
        i > 0 and all(_NUMBER.fullmatch(row[i].strip()) for row in block.rows if i < len(row))
        for i in range(columns)
    ]


def _pdf_block(block: Block, styles: dict[str, ParagraphStyle], width: float) -> list[object]:
    if block.kind == "para":
        return [Paragraph(_pdf_text(block.text), styles["body"]), Spacer(1, 6)]
    if block.kind == "bullets":
        out: list[object] = []
        if block.caption:
            out.append(Paragraph(f"<b>{_pdf_text(block.caption)}</b>", styles["body"]))
        out.append(
            ListFlowable(
                [ListItem(Paragraph(_pdf_text(item), styles["body"])) for item in block.items],
                bulletType="bullet",
                leftIndent=12,
            )
        )
        return [*out, Spacer(1, 6)]
    # Flat on purpose: a KeepTogether nested in the heading's KeepTogether makes reportlab push
    # every section to a new page. Long tables split across pages with the header repeated.
    parts: list[object] = [_pdf_table(block, styles, width)]
    if block.caption:
        parts.append(Paragraph(_pdf_text(block.caption), styles["small"]))
    return [*parts, Spacer(1, 8)]


def save_ic_pdf(note: IcNote, path: Path) -> None:
    if path.suffix.lower() != ".pdf":
        raise ValueError("PDF path must end in .pdf")
    path.parent.mkdir(parents=True, exist_ok=True)
    styles = _styles()
    width = A4[0] - 4 * cm
    story: list[object] = [Paragraph(_pdf_text(note.title), styles["title"])]
    if note.banner:
        story.append(Paragraph(_pdf_text(f"DRAFT: {note.banner}"), styles["banner"]))
    memo = Table(
        [
            [
                Paragraph(f"<b>{_pdf_text(a)}</b>", styles["body"]),
                Paragraph(_pdf_text(b), styles["body"]),
            ]
            for a, b in note.memo
        ],
        colWidths=[width * 0.15, width * 0.85],
    )
    story.extend([memo, Spacer(1, 10)])
    for part in note.sections:
        head: list[object] = [Paragraph(_pdf_text(part.title), styles["h1"])]
        if part.ai_draft:
            head.append(Paragraph(_pdf_text(AI_DRAFT_LABEL), styles["small"]))
        flow = [item for block in part.blocks for item in _pdf_block(block, styles, width)]
        # Keep the heading with the start of its content so it never ends a page alone.
        story.append(KeepTogether([*head, *flow[:1]]))
        story.extend(flow[1:])
    if note.sources:
        story.append(Paragraph("Annexure: where each figure comes from", styles["h1"]))
        story.extend(
            _pdf_block(
                Block("table", header=("Item", "Document", "PDF page"), rows=tuple(note.sources)),
                styles,
                width,
            )
        )

    def _footer(canvas: object, doc: object) -> None:
        canvas.saveState()  # type: ignore[attr-defined]
        canvas.setFont("Helvetica", 7)  # type: ignore[attr-defined]
        canvas.setFillColor(colors.HexColor("#595959"))  # type: ignore[attr-defined]
        canvas.drawString(2 * cm, 1.1 * cm, FOOTER)  # type: ignore[attr-defined]
        canvas.drawRightString(A4[0] - 2 * cm, 1.1 * cm, f"Page {doc.page}")  # type: ignore[attr-defined]
        canvas.restoreState()  # type: ignore[attr-defined]

    SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=9 * cm / 5,
        bottomMargin=9 * cm / 5,
        subject=note.state_hash,
        title=note.title,
        pageCompression=0,
        invariant=1,
    ).build(story, onFirstPage=_footer, onLaterPages=_footer)
