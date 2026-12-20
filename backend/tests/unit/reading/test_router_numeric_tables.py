"""T-OCR-10..13: numeric tables with a good text layer are not sent to OCR (ADR 0038)."""

from __future__ import annotations

import pytest
from app.reading.router import PageClass, classify_page, metrics_from_text

# A financial-table page: many one-character tokens that are digits, signs and brackets.
NUMERIC_TABLE = "Particulars Note FY 2025 FY 2024\n" + "\n".join(
    f"Item {n} 5 - ( 3 ) 7 2 9 - 1 4 ( 8 )" for n in range(30)
)


@pytest.mark.unit
def test_numeric_table_with_text_layer_stays_digital() -> None:
    metrics = metrics_from_text(NUMERIC_TABLE, 0.0)

    assert metrics.words >= 20
    assert classify_page(metrics) is PageClass.DIGITAL


@pytest.mark.unit
def test_single_char_ratio_counts_letters_only() -> None:
    # 3 of 6 tokens are single characters, but only "a" is a letter.
    metrics = metrics_from_text("a 5 - word another third", 0.0)

    assert metrics.single_char_word_ratio == pytest.approx(1 / 6)


@pytest.mark.unit
def test_real_scan_with_no_text_layer_still_goes_to_ocr() -> None:
    assert classify_page(metrics_from_text("3", 0.62)) is PageClass.OCR


@pytest.mark.unit
def test_letter_by_letter_text_layer_still_goes_to_ocr() -> None:
    spaced = " ".join("T h e c o m p a n y r e p o r t e d r e v e n u e " * 3)

    assert classify_page(metrics_from_text(spaced, 0.0)) is PageClass.OCR
