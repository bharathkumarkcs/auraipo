"""P2.6: RapidOCR on a rendered (image-only) crop of the price-band ad, and Hindi digits.

The crop is rendered from the PDF, so the engine sees pixels only. Measured once on this page
(dense A3 newspaper layout): word recall against the text layer is about 0.43 at 150 dpi, which is
poor. The test therefore asserts only that the engine reads the headline; the recall figure is
recorded in reports/bench/reader.json, not claimed as a pass. Devanagari model: UNSURE.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from app.reading.ocr import RapidOcrEngine, convert_devanagari_digits, ocr_page
from app.reading.pdf import PdfFile
from app.reading.router import PageClass
from PIL import Image

PDF = (
    Path(__file__).resolve().parents[4] / "samples" / "tonbo_imaging" / "Tonbo_Price_Band_Ad_JM.pdf"
)
pytest.importorskip("rapidocr_onnxruntime")
DPI = 150
CROP_FRACTION = 0.2


@pytest.mark.module
@pytest.mark.skipif(not PDF.is_file(), reason="price-band ad not present")
def test_ocr_reads_the_headline_of_an_image_only_crop() -> None:
    with PdfFile(PDF) as pdf:
        full = Image.open(io.BytesIO(pdf.render_png(0, dpi=DPI)))
    width, height = full.size
    buffer = io.BytesIO()
    full.crop((0, 0, width, int(height * CROP_FRACTION))).save(buffer, format="PNG")

    result = ocr_page(RapidOcrEngine(), buffer.getvalue(), dpi=DPI)

    text = "".join(w.text for w in result.words).lower().replace(" ", "")
    assert result.page_class is PageClass.OCR
    assert "publicannouncement" in text
    assert all(w.x1 > w.x0 and w.bottom > w.top for w in result.words)


@pytest.mark.unit
def test_hindi_digits_convert_to_ascii() -> None:
    assert convert_devanagari_digits("१२,३४५.६७") == "12,345.67"
