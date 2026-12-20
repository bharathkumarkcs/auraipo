"""A scanned companion page is read by OCR and its values are flagged for review. SYNTHETIC."""

from __future__ import annotations

import io
from decimal import Decimal
from pathlib import Path

from app.reading.companion_job import OCR_FLAG, candidate_rows, read_companion
from app.reading.ocr import OcrWord
from app.vault.registry import DocType
from reportlab.pdfgen import canvas


class _ScanOcr:
    """Recognises one advert line on any page (pixel boxes at 200 dpi)."""

    def recognise(self, png: bytes, dpi: int) -> list[OcrWord]:
        words = [
            "Price",
            "Band",
            "Rs.",
            "120",
            "to",
            "Rs.",
            "126",
            "per",
            "Equity",
            "Share",
        ]
        out, x = [], 100.0
        for word in words:
            out.append(
                OcrWord(
                    text=word,
                    x0=x,
                    top=200,
                    x1=x + 60,
                    bottom=230,
                    conf=Decimal("0.95"),
                )
            )
            x += 70
        return out


def _blank_pdf(path: Path) -> Path:
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.rect(50, 50, 400, 600)  # a drawing, no text layer
    pdf.showPage()
    pdf.save()
    path.write_bytes(buffer.getvalue())
    return path


def test_a_scanned_advert_is_read_by_ocr_and_flagged(tmp_path: Path) -> None:
    pdf = _blank_pdf(tmp_path / "scan.pdf")
    outcome = read_companion(
        DocType.PRICE_BAND_AD,
        pdf,
        document_id="doc",
        rank=2,
        ocr_factory=_ScanOcr,
        dpi=100,
    )
    found = {c.key: c for c in outcome.candidates}
    assert found["issue.price_band_cap"].decimal_value == Decimal("126")
    assert OCR_FLAG in found["issue.price_band_cap"].flags
    assert OCR_FLAG in outcome.flags
    rows = {row.field_key: row for row in candidate_rows("deal", "doc", outcome)}
    assert rows["issue.price_band_cap"].reader == "OCR"


def test_without_an_ocr_engine_a_scanned_page_gives_nothing(tmp_path: Path) -> None:
    pdf = _blank_pdf(tmp_path / "scan.pdf")
    outcome = read_companion(DocType.PRICE_BAND_AD, pdf, document_id="doc", rank=2)
    assert "issue.price_band_cap" in outcome.not_found
    assert OCR_FLAG not in outcome.flags


def test_a_text_layer_of_unmapped_glyphs_counts_as_a_scan() -> None:
    from app.reading.companion_job import is_scanned_text

    assert is_scanned_text("\ufffd\ufffd \ufffd\ufffd\ufffd\n" * 20)
    assert is_scanned_text("")
    assert not is_scanned_text("Price Band Rs. 120 to Rs. 126 per Equity Share, Bid Lot 119")
