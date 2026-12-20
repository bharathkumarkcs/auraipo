"""T-OCR-01..20: page routing and OCR (Spec Annex D.3, Annex H). SYNTHETIC inputs, fake engines.

Routing: digital, garbled, scanned, blank and unreadable pages. OCR: unreadable and low-confidence
results, English and Hindi advert words, mixed script, Devanagari digits, boxes in PDF points, and
the pipeline's flag on values read from a scanned page.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from app.reading.ocr import OcrWord, convert_devanagari_digits, ocr_page
from app.reading.router import PageClass, classify_page, metrics_from_text

pytestmark = pytest.mark.unit

PROSE = "The Offer comprises an offer for sale of equity shares by the selling shareholders. " * 2
TABLE = "Revenue from operations 360.08 3,626.48 4,690.80 Total income 373.24 3,699.39 4,743.90"
LETTERS = "R e v e n u e f r o m o p e r a t i o n s"
HINDI = "मूल्य बैंड ₹ ४०० से ₹ ४२० प्रति इक्विटी शेयर, न्यूनतम बोली ३५ इक्विटी शेयर"

ROUTING = [
    pytest.param(PROSE, 0.0, False, PageClass.DIGITAL, id="T-OCR-01-digital-prose"),
    pytest.param(TABLE, 0.0, False, PageClass.DIGITAL, id="T-OCR-02-digital-numeric-table"),
    pytest.param("Rev" + "�" * 10 + PROSE, 0.0, False, PageClass.OCR, id="T-OCR-03-replacement"),
    pytest.param("" * 6 + PROSE[:60], 0.0, False, PageClass.OCR, id="T-OCR-04-pua"),
    pytest.param(LETTERS, 0.0, False, PageClass.OCR, id="T-OCR-05-letter-by-letter"),
    pytest.param("p. 12", 0.95, False, PageClass.OCR, id="T-OCR-06-scanned-image-page"),
    pytest.param("", 0.0, True, PageClass.BLANK, id="T-OCR-07-blank"),
    pytest.param("", 0.0, False, PageClass.UNREADABLE, id="T-OCR-08-no-text-not-blank"),
    pytest.param("Logo 2026", 0.2, False, PageClass.DIGITAL, id="T-OCR-09-short-text-small-image"),
    pytest.param(HINDI, 0.0, False, PageClass.DIGITAL, id="T-OCR-10-hindi-text-layer"),
]


@pytest.mark.parametrize(("text", "image_area", "blank", "expected"), ROUTING)
def test_page_routing(text: str, image_area: float, blank: bool, expected: PageClass) -> None:
    assert classify_page(metrics_from_text(text, image_area), is_blank=blank) is expected


class _Engine:
    def __init__(self, words: list[OcrWord]) -> None:
        self._words = words

    def recognise(self, png: bytes, dpi: int) -> list[OcrWord]:
        return self._words


def _word(text: str, x0: float, conf: str, top: float = 20, x1: float | None = None) -> OcrWord:
    right = x0 + 10 * len(text) if x1 is None else x1
    return OcrWord(text=text, x0=x0, top=top, x1=right, bottom=top + 16, conf=Decimal(conf))


def test_T_OCR_11_no_words_on_a_blank_render_is_blank() -> None:
    result = ocr_page(_Engine([]), b"png", dpi=144, is_blank=True)
    assert result.page_class is PageClass.BLANK and result.words == []


def test_T_OCR_12_no_words_is_unreadable() -> None:
    result = ocr_page(_Engine([_word("   ", 10, "0.99")]), b"png", dpi=144)
    assert result.page_class is PageClass.UNREADABLE and result.unreadable


def test_T_OCR_13_low_mean_confidence_is_unreadable_and_gives_no_words() -> None:
    result = ocr_page(
        _Engine([_word("Price", 10, "0.30"), _word("Band", 80, "0.40")]), b"p", dpi=144
    )
    assert result.page_class is PageClass.UNREADABLE
    assert result.words == [] and result.ocr_text == ""
    assert result.mean_confidence == Decimal("0.35")


def test_T_OCR_14_english_advert_words_come_back_in_pdf_points() -> None:
    result = ocr_page(
        _Engine([_word("Price", 144, "0.95"), _word("Band:", 216, "0.93")]),
        b"png",
        dpi=144,
    )
    assert result.page_class is PageClass.OCR
    assert result.ocr_text == "Price Band:"
    first = result.words[0]
    assert (first.x0, first.top) == (72.0, 10.0)  # 144 dpi -> half the pixel position


def test_T_OCR_15_hindi_advert_devanagari_digits_become_ascii() -> None:
    result = ocr_page(
        _Engine([_word("मूल्य बैंड:", 20, "0.91"), _word("₹ ४०० से ₹ ४२०", 140, "0.90")]),
        b"png",
        dpi=150,
    )
    assert result.ocr_text == "मूल्य बैंड: ₹ 400 से ₹ 420"
    assert [w.text for w in result.words][-1] == "₹ 400 से ₹ 420"


def test_T_OCR_16_mixed_script_line_keeps_both_scripts() -> None:
    assert convert_devanagari_digits("न्यूनतम बोली ३५ shares, INR 1,४७०") == (
        "न्यूनतम बोली 35 shares, INR 1,470"
    )


def test_T_OCR_17_a_weak_line_is_flagged_while_the_page_stays_readable() -> None:
    words = [_word("Price", 10, "0.98", top=20), _word("1,2O0", 10, "0.55", top=60)]
    result = ocr_page(_Engine(words), b"png", dpi=72, min_line_confidence=Decimal("0.75"))
    assert result.page_class is PageClass.OCR
    assert [ln.text for ln in result.flagged_lines] == ["1,2O0"]
    assert result.flagged_lines[0].flag_reason == "LOW_OCR_CONFIDENCE"


def test_T_OCR_18_a_word_without_a_box_is_text_but_not_a_citable_word() -> None:
    words = [_word("Price", 10, "0.95"), _word("Band", 90, "0.95", x1=90)]
    result = ocr_page(_Engine(words), b"png", dpi=72)
    assert result.ocr_text == "Price Band"
    assert [w.text for w in result.words] == ["Price"]


def test_T_OCR_19_values_from_a_scanned_page_are_flagged_for_review(
    tmp_path: Path,
) -> None:
    from app.reading.pipeline import OCR_FLAG, run_ocr_pass
    from tests.unit.reading.test_pipeline_ocr import _FakeOcr, _scan_pdf

    path = tmp_path / "scan.pdf"
    path.write_bytes(_scan_pdf())
    ocr = run_ocr_pass(path, (1,), lambda: _FakeOcr())
    assert ocr.candidates and all(OCR_FLAG in c.flags for c in ocr.candidates)


def test_T_OCR_20_with_no_engine_scanned_pages_stay_pending(tmp_path: Path) -> None:
    from app.reading.job import summarise
    from app.reading.pipeline import run_pipeline
    from tests.unit.reading.test_pipeline_ocr import _scan_pdf

    path = tmp_path / "scan.pdf"
    path.write_bytes(_scan_pdf())
    summary = summarise(run_pipeline(path))
    assert summary["ocr_pages_pending"] == 1 and summary["ocr_pages_read"] == 0
