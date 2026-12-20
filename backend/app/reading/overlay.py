"""Page-image request rules and normalised box overlay data (P2.10). Pure functions, Decimal only.

Boxes are PDF points with the origin at the top left (as the readers report them). The overlay
uses fractions of the page (0 to 1) so the browser can draw them at any zoom.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from decimal import ROUND_HALF_EVEN, Decimal

from pydantic import BaseModel, ConfigDict

from app.reading.types import Box, Row

MIN_DPI = 50
MAX_DPI = 300
FRACTION_PLACES = Decimal("0.000001")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class NormBox(BaseModel):
    model_config = ConfigDict(frozen=True)

    x0: Decimal
    y0: Decimal
    x1: Decimal
    y1: Decimal


class OverlayItem(BaseModel):
    model_config = ConfigDict(frozen=True)

    page_index: int
    label: str
    box: NormBox


def _fraction(value: float, size: float) -> Decimal:
    fraction = Decimal(str(value)) / Decimal(str(size))
    clamped = min(Decimal(1), max(Decimal(0), fraction))
    return clamped.quantize(FRACTION_PLACES, rounding=ROUND_HALF_EVEN)


def normalise_box(box: Box, page_width: float, page_height: float) -> NormBox:
    if page_width <= 0 or page_height <= 0:
        raise ValueError("page size must be positive")
    return NormBox(
        x0=_fraction(box.x0, page_width),
        y0=_fraction(box.top, page_height),
        x1=_fraction(box.x1, page_width),
        y1=_fraction(box.bottom, page_height),
    )


def overlay_for_rows(
    rows: Sequence[Row], page_width: float, page_height: float
) -> list[OverlayItem]:
    return [
        OverlayItem(
            page_index=row.pdf_page_index,
            label=row.label,
            box=normalise_box(row.box, page_width, page_height),
        )
        for row in rows
    ]


def clamp_dpi(dpi: int) -> int:
    return max(MIN_DPI, min(MAX_DPI, dpi))


def image_cache_key(sha256: str, page_index: int, dpi: int) -> str:
    """Stable key for a rendered page: the file checksum, the page and the clamped dpi."""
    if not _SHA256.match(sha256):
        raise ValueError("sha256 must be 64 lower-case hex characters")
    if page_index < 0:
        raise ValueError("page index must not be negative")
    return hashlib.sha256(f"{sha256}:{page_index}:{clamp_dpi(dpi)}".encode()).hexdigest()
