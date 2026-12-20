"""run_pipeline on small SYNTHETIC PDFs: counts, stage guards, and a corrupt file."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from app.reading import pipeline
from app.reading.pipeline import run_pipeline
from reportlab.pdfgen import canvas
from tests.module.p2_helpers import make_pdf

pytestmark = pytest.mark.unit

ROWS = (
    ("Revenue from operations", "360.08", "3,626.48", "4,690.80"),
    ("Other income", "13.16", "72.91", "53.10"),
    ("Total income", "373.24", "3,699.39", "4,743.90"),
    ("Cost of materials consumed", "120.10", "1,402.20", "1,980.40"),
    ("Employee benefits expense", "80.20", "900.10", "800.30"),
    ("Total expenses", "300.30", "3,100.50", "3,400.70"),
)


def _statement_pdf() -> bytes:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.drawString(72, 780, "Restated statement of profit and loss")
    pdf.drawString(72, 765, "(in INR million)")
    pdf.drawString(72, 740, "Particulars")
    for x, head in ((300, "Mar 2026"), (380, "Mar 2025"), (460, "Mar 2024")):
        pdf.drawRightString(x + 50, 740, head)
    for n, (label, *values) in enumerate(ROWS):
        y = 715 - 15 * n
        pdf.drawString(72, y, label)
        for x, value in zip((300, 380, 460), values, strict=True):
            pdf.drawRightString(x + 50, y, value)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_a_text_pdf_is_routed_digital_and_the_statement_page_is_found(
    tmp_path: Path,
) -> None:
    path = tmp_path / "s.pdf"
    path.write_bytes(_statement_pdf())
    result = run_pipeline(path)
    assert result.pdf_pages == 1 and result.routing == {"DIGITAL": 1}
    assert result.statement_pages == (0,) and result.crashes == ()
    assert set(result.seconds) >= {"read_text", "routing", "facts", "financials"}


def test_a_pdf_with_no_statement_has_no_financial_candidates(tmp_path: Path) -> None:
    path = tmp_path / "p.pdf"
    path.write_bytes(make_pdf("RED HERRING PROSPECTUS", pages=2))
    result = run_pipeline(path)
    assert result.statement_pages == ()
    assert not [c for c in result.candidates if c.kind == "financial"]


def test_a_failing_stage_is_recorded_by_class_only_and_the_others_still_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(_texts: list[str], _page_words=None, _sections=None):  # type: ignore[no-untyped-def]
        raise ValueError("C:\\private\\path text")

    monkeypatch.setattr(pipeline, "extract_facts", boom)
    path = tmp_path / "p.pdf"
    path.write_bytes(_statement_pdf())
    result = run_pipeline(path)
    assert [(c.stage, c.error_type) for c in result.crashes] == [("facts", "ValueError")]
    assert "private" not in result.model_dump_json()
    assert result.statement_pages == (0,)


def test_a_corrupt_pdf_raises_so_the_job_fails(tmp_path: Path) -> None:
    path = tmp_path / "bad.pdf"
    path.write_bytes(b"%PDF-1.4\nnot really a pdf\n")
    with pytest.raises(Exception):  # noqa: B017 - the class comes from the PDF library
        run_pipeline(path)
