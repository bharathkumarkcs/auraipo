"""PDF access with pypdfium2: page text, page size, page images, image area, page edges.

PyMuPDF is never used (licence). Page indexes are 0-based everywhere in this package; the
`pdf_page_index` stored with evidence is index + 1 only at the vault boundary.
"""

from __future__ import annotations

import io
import threading
import warnings
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
from pydantic import BaseModel, ConfigDict

EDGE_FRACTION = 0.12  # top and bottom share of the page used for printed page labels (D.2)


class PageEdges(BaseModel):
    model_config = ConfigDict(frozen=True)

    top: str
    bottom: str


PDFIUM_LOCK = threading.RLock()
"""PDFium is not thread-safe. Every call into it from this package (and from the upload route)
holds this lock; pages and text pages are closed explicitly so no finalizer runs PDFium code on a
random thread. Without it a parse job and a page-image request can corrupt the heap."""


class PdfFile:
    """One open PDF. Use as a context manager or call `close()`."""

    def __init__(self, path: Path) -> None:
        self.path = path
        with PDFIUM_LOCK:
            self._pdf = pdfium.PdfDocument(str(path))

    def __enter__(self) -> PdfFile:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        with PDFIUM_LOCK:
            self._pdf.close()

    def __len__(self) -> int:
        with PDFIUM_LOCK:
            return len(self._pdf)

    @contextmanager
    def _page(self, index: int) -> Iterator[Any]:
        with PDFIUM_LOCK:
            page = self._pdf[index]
            try:
                yield page
            finally:
                page.close()

    def page_size(self, index: int) -> tuple[float, float]:
        with self._page(index) as page:
            width, height = page.get_size()
        return float(width), float(height)

    def page_text(self, index: int) -> str:
        with self._page(index) as page, warnings.catch_warnings():
            warnings.simplefilter("ignore")
            textpage = page.get_textpage()
            try:
                text = textpage.get_text_range()
            finally:
                textpage.close()
        return str(text).replace("\r\n", "\n").replace("\r", "\n")

    def all_text(self) -> list[str]:
        return [self.page_text(i) for i in range(len(self))]

    def edges(self, index: int) -> PageEdges:
        """Text in the top and bottom 12% of the page (for printed page labels)."""
        with self._page(index) as page:
            width, height = page.get_size()
            textpage = page.get_textpage()
            try:
                band = height * EDGE_FRACTION
                top = textpage.get_text_bounded(
                    left=0, bottom=height - band, right=width, top=height
                )
                bottom = textpage.get_text_bounded(left=0, bottom=0, right=width, top=band)
            finally:
                textpage.close()
        return PageEdges(
            top=str(top).replace("\r\n", "\n"), bottom=str(bottom).replace("\r\n", "\n")
        )

    def image_area_ratio(self, index: int) -> float:
        """Share of the page covered by embedded images (bounding boxes, overlaps ignored)."""
        with self._page(index) as page:
            width, height = page.get_size()
            area = 0.0
            for obj in page.get_objects(filter=[pdfium.raw.FPDF_PAGEOBJ_IMAGE]):
                left, bottom, right, top = obj.get_pos()
                area += max(0.0, right - left) * max(0.0, top - bottom)
        return min(1.0, area / (width * height)) if width and height else 0.0

    def render_png(self, index: int, dpi: int = 150) -> bytes:
        with self._page(index) as page:
            image = page.render(scale=dpi / 72).to_pil()
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()

    def is_blank_image(self, index: int, dpi: int = 50, threshold: int = 250) -> bool:
        """True when a low-resolution render has no pixel darker than `threshold`."""
        with self._page(index) as page:
            image = page.render(scale=dpi / 72).to_pil().convert("L")
        low, _ = image.getextrema()
        return bool(low >= threshold)
