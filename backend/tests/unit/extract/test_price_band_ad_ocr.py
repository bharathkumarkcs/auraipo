"""A scanned price band advert read by OCR: spaces are often lost and the rupee sign is read as
"R". The advert reader still finds the terms, and OCR stops after the page that prints them.

All numbers here are SYNTHETIC.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.extract.companion_documents import prints_offer_terms, read_price_band_ad
from app.reading import companion_job
from app.reading.ocr import OcrLine, OcrResult
from app.reading.router import PageClass

OCR_PAGE = """MONDAY, MARCH 2, 2026 WWW.EXAMPLE.COM
PRICEBAND:R120.00TO126.00PEREQUITYSHAREBEARINGFACEVALUEOF?2EACH
ANDINMULTIPLESOF110EQUITYSHARESOFFACEVALUEOF?2EACHTHEREAFTER.
At Floor Price of 120.00 ( in million) At Cap Price of 126.00 ( in million)
Offer for Sale 1,000,000 119.50* 1,000,000 125.50
BID/OFFEROPENSON:THURSDAY,MARCH5,2026
"""


def _found(pages: list[str]) -> dict[str, object]:
    return {c.key: c for c in read_price_band_ad(pages, document_id="ad") if c.status == "FOUND"}


@pytest.mark.unit
def test_ocr_text_without_spaces_gives_band_lot_and_open_date() -> None:
    found = _found([OCR_PAGE])
    values = {k: getattr(c, "decimal_value", None) or getattr(c, "value", None)
              for k, c in found.items()}  # fmt: skip
    assert values["issue.price_band_floor"] == Decimal("120.00")
    assert values["issue.price_band_cap"] == Decimal("126.00")
    assert values["issue.lot_size"] == Decimal("110")
    assert values["issue.open_date"] == "2026-03-05"


@pytest.mark.unit
def test_offer_for_sale_amount_at_cap_is_read_with_its_unit() -> None:
    ofs = _found([OCR_PAGE])["issue.ofs_amount"]
    assert (ofs.decimal_value, ofs.unit) == (Decimal("125.50"), "INR million")  # type: ignore[attr-defined]
    assert ofs.quote.startswith("Offer for Sale")  # type: ignore[attr-defined]


@pytest.mark.unit
def test_offer_for_sale_row_without_a_unit_heading_is_not_read() -> None:
    page = OCR_PAGE.replace("( in million)", "")
    assert "issue.ofs_amount" not in _found([page])


@pytest.mark.unit
def test_prints_offer_terms() -> None:
    assert prints_offer_terms(OCR_PAGE)
    assert prints_offer_terms("BIDSCANBEMADEFORAMINIMUMOF21EQUITYSHARES")  # band unreadable
    assert not prints_offer_terms("Risk factors continue on this page")


class _Pdf:
    def __init__(self) -> None:
        self.rendered: list[int] = []

    def render_png(self, index: int, dpi: int = 150) -> bytes:
        self.rendered.append(index)
        return b"png"


@pytest.mark.unit
def test_advert_ocr_stops_after_the_price_band_page(monkeypatch: pytest.MonkeyPatch) -> None:
    texts = {0: "Front matter of the advert", 1: OCR_PAGE, 2: "risk factors", 3: "more"}

    def fake_ocr(engine: object, png: bytes, dpi: int) -> OcrResult:
        index = pdf.rendered[-1]
        line = OcrLine(text=texts[index], confidence=Decimal("0.9"),
                       min_word_confidence=Decimal("0.9"), top=0, bottom=1)  # fmt: skip
        return OcrResult(page_class=PageClass.OCR, words=[], lines=(line,))

    pdf = _Pdf()
    monkeypatch.setattr(companion_job, "ocr_page", fake_ocr)
    pages = ["", "", "", ""]
    read = companion_job._ocr_scanned_pages(
        pdf, pages, lambda: object(), 200, stop_after=prints_offer_terms  # type: ignore[arg-type]
    )
    assert pdf.rendered == [0, 1]
    assert read == frozenset({0, 1})
    assert companion_job._skipped_ocr_flags(pages, read) == ("OCR_NOT_RUN_ON_PAGES:3,4",)
