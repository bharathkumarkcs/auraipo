"""Tests for A22: OCR line-level confidence threshold and noisy-scan candidate guard."""

from __future__ import annotations

import io
from decimal import Decimal

import pytest
from app.extract.financials import extract_financials
from app.extract.prediction_export import is_auto_acceptable
from app.reading.ocr import OcrWord, load_ocr_line_threshold, ocr_page
from app.reading.table_reader import read_tables
from PIL import Image, ImageDraw, ImageFilter


def _render_degraded_scan() -> bytes:
    """Create a deliberately blurred and skewed synthetic financial scan image."""
    img = Image.new("L", (800, 300), color=255)
    draw = ImageDraw.Draw(img)
    draw.text((40, 40), "Restated Consolidated Statement of Profit and Loss", fill=30)
    draw.text((40, 80), "(in INR million)   2026   2025   2024", fill=30)
    draw.text((40, 120), "Revenue from operations   100.00   90.00   80.00", fill=30)
    draw.text((40, 160), "Profit after tax   25.00   20.00   15.00", fill=80)
    degraded = img.filter(ImageFilter.GaussianBlur(radius=1.8)).rotate(1.5, fillcolor=255)
    buf = io.BytesIO()
    degraded.save(buf, format="PNG")
    return buf.getvalue()


class _DegradedOcrEngine:
    """Simulated OCR engine scoring crisp header lines high and blurred noisy lines low."""

    def recognise(self, png: bytes, dpi: int) -> list[OcrWord]:
        assert len(png) > 100 and dpi == 150
        return [
            # Line 1: crisp heading (mean 0.94 >= 0.75)
            OcrWord(text="Restated", x0=80, top=80, x1=150, bottom=96, conf=Decimal("0.94")),
            OcrWord(text="Profit", x0=160, top=80, x1=210, bottom=96, conf=Decimal("0.95")),
            OcrWord(text="Loss", x0=220, top=80, x1=260, bottom=96, conf=Decimal("0.93")),
            # Line 2: period headers
            OcrWord(text="2026", x0=700, top=110, x1=750, bottom=126, conf=Decimal("0.92")),
            OcrWord(text="2025", x0=840, top=110, x1=890, bottom=126, conf=Decimal("0.92")),
            OcrWord(text="2024", x0=980, top=110, x1=1030, bottom=126, conf=Decimal("0.92")),
            # Line 3: crisp revenue row (0.91 >= 0.75)
            OcrWord(text="Revenue", x0=80, top=150, x1=145, bottom=166, conf=Decimal("0.91")),
            OcrWord(text="from", x0=152, top=150, x1=185, bottom=166, conf=Decimal("0.90")),
            OcrWord(
                text="operations",
                x0=192,
                top=150,
                x1=270,
                bottom=166,
                conf=Decimal("0.92"),
            ),
            OcrWord(text="100.00", x0=700, top=150, x1=750, bottom=166, conf=Decimal("0.93")),
            OcrWord(text="90.00", x0=840, top=150, x1=890, bottom=166, conf=Decimal("0.91")),
            OcrWord(text="80.00", x0=980, top=150, x1=1030, bottom=166, conf=Decimal("0.92")),
            # Line 4: crisp other income row (0.91 >= 0.75) -> satisfies MIN_STRONG_LINES=3
            OcrWord(text="Other", x0=80, top=170, x1=130, bottom=186, conf=Decimal("0.92")),
            OcrWord(text="income", x0=138, top=170, x1=195, bottom=186, conf=Decimal("0.91")),
            OcrWord(text="10.00", x0=700, top=170, x1=750, bottom=186, conf=Decimal("0.91")),
            OcrWord(text="10.00", x0=840, top=170, x1=890, bottom=186, conf=Decimal("0.91")),
            OcrWord(text="10.00", x0=980, top=170, x1=1030, bottom=186, conf=Decimal("0.91")),
            # Line 5: blurred/skewed PAT row (0.58 < 0.75 -> LOW_OCR_CONFIDENCE)
            OcrWord(text="Profit", x0=80, top=190, x1=130, bottom=206, conf=Decimal("0.60")),
            OcrWord(text="after", x0=136, top=190, x1=175, bottom=206, conf=Decimal("0.58")),
            OcrWord(text="tax", x0=182, top=190, x1=210, bottom=206, conf=Decimal("0.55")),
            OcrWord(text="25.00", x0=700, top=190, x1=750, bottom=206, conf=Decimal("0.56")),
            OcrWord(text="20.00", x0=840, top=190, x1=890, bottom=206, conf=Decimal("0.59")),
            OcrWord(text="15.00", x0=980, top=190, x1=1030, bottom=206, conf=Decimal("0.60")),
        ]


@pytest.mark.unit
def test_degraded_scan_flags_low_confidence_lines_and_blocks_auto_accept() -> None:
    threshold = load_ocr_line_threshold()
    assert Decimal("0.50") < threshold < Decimal("0.95")

    png = _render_degraded_scan()
    result = ocr_page(_DegradedOcrEngine(), png, dpi=150)

    assert len(result.lines) == 5
    assert len(result.flagged_lines) == 1
    low_line = result.flagged_lines[0]
    assert "Profit" in low_line.text
    assert low_line.confidence < threshold
    assert low_line.flagged is True
    assert low_line.flag_reason == "LOW_OCR_CONFIDENCE"

    tables = read_tables(result.words, page_index=0, page_width=612, page_height=792)
    extracted = extract_financials(tables)
    by_key = {c.key: c for c in extracted.candidates}

    rev = by_key["fin.revenue_from_operations"]
    pat = by_key["fin.pat"]
    assert not any(f.code == "LOW_OCR_CONFIDENCE" for f in rev.flags)
    assert any(f.code == "LOW_OCR_CONFIDENCE" for f in pat.flags)
    assert is_auto_acceptable(pat) is False
