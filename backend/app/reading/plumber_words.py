"""Word boxes with pdfplumber (MIT). One page at a time; about 0.19 s a page (Annex N.1).

When pdfplumber cannot read a page (pdfminer finds no page tree in some offer documents), the
words come from pdfium character boxes instead (`app.reading.pdfium_words`), so the page is still
read and nothing is guessed.
"""

from __future__ import annotations

from pathlib import Path

import pdfplumber

from app.reading.pdfium_words import PdfiumWords
from app.reading.types import Word


class PlumberWords:
    """Keeps one pdfplumber document open so many pages can be read cheaply."""

    def __init__(self, path: Path) -> None:
        self._pdf = pdfplumber.open(str(path))
        self._path = path
        self._fallback: PdfiumWords | None = None

    def _pdfium(self) -> PdfiumWords:
        if self._fallback is None:
            self._fallback = PdfiumWords(self._path)
        return self._fallback

    @property
    def used_fallback(self) -> bool:
        return self._fallback is not None

    def __enter__(self) -> PlumberWords:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        self._pdf.close()
        if self._fallback is not None:
            self._fallback.close()

    def page_size(self, index: int) -> tuple[float, float]:
        if index >= len(self._pdf.pages):
            return self._pdfium().page_size(index)
        page = self._pdf.pages[index]
        return float(page.width), float(page.height)

    def words(self, index: int) -> list[Word]:
        if index >= len(self._pdf.pages):
            return self._pdfium().words(index)
        page = self._pdf.pages[index]
        out: list[Word] = []
        for raw in page.extract_words(x_tolerance=3, y_tolerance=3, keep_blank_chars=False):
            out.append(
                Word(
                    text=str(raw["text"]),
                    x0=float(raw["x0"]),
                    x1=float(raw["x1"]),
                    top=float(raw["top"]),
                    bottom=float(raw["bottom"]),
                )
            )
        page.flush_cache()
        return out
