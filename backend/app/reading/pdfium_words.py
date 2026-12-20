"""Word boxes from pdfium character boxes (pypdfium2, Apache-2.0 / BSD-3-Clause).

Used only when pdfplumber cannot read a page: some offer documents have a page tree pdfminer does
not parse (it reports no pages), while pdfium reads every page. Characters are joined into words
the way pdfplumber does it (a space, a line change or a horizontal gap ends a word), and boxes are
turned to the top-left origin the table reader expects.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pypdfium2 as pdfium

from app.reading.types import Word

X_TOLERANCE = 3.0
Y_TOLERANCE = 3.0
Char = tuple[str, float, float, float, float]  # text, left, bottom, right, top (PDF points)


def chars_to_words(chars: Sequence[Char], page_height: float) -> list[Word]:
    words: list[Word] = []
    text: list[str] = []
    box: list[float] = []  # left, bottom, right, top

    def flush() -> None:
        if text:
            words.append(
                Word(
                    text="".join(text),
                    x0=box[0],
                    x1=box[2],
                    top=page_height - box[3],
                    bottom=page_height - box[1],
                )
            )
        text.clear()
        box.clear()

    for ch, left, bottom, right, top in chars:
        if not ch or ch.isspace() or right <= left:
            flush()
            continue
        if box and (left - box[2] > X_TOLERANCE or abs(bottom - box[1]) > Y_TOLERANCE):
            flush()
        if not box:
            box.extend([left, bottom, right, top])
        else:
            box[0], box[1] = min(box[0], left), min(box[1], bottom)
            box[2], box[3] = max(box[2], right), max(box[3], top)
        text.append(ch)
    flush()
    return words


class PdfiumWords:
    """Same interface as PlumberWords (words, page_size, close) on a pdfium document."""

    def __init__(self, path: Path) -> None:
        self._doc = pdfium.PdfDocument(str(path))

    def __len__(self) -> int:
        return len(self._doc)

    def close(self) -> None:
        self._doc.close()

    def page_size(self, index: int) -> tuple[float, float]:
        width, height = self._doc[index].get_size()
        return float(width), float(height)

    def words(self, index: int) -> list[Word]:
        page = self._doc[index]
        text_page = page.get_textpage()
        try:
            height = float(page.get_height())
            chars: list[Char] = []
            for k in range(text_page.count_chars()):
                left, bottom, right, top = text_page.get_charbox(k)
                chars.append((text_page.get_text_range(k, 1), left, bottom, right, top))
            return chars_to_words(chars, height)
        finally:
            text_page.close()
            page.close()
