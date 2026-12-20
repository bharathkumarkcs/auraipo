"""Unit, scale and basis detection (Annex D.6). A default is never assumed."""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.reading.numbers import SCALE_WORDS

UNIT_UNKNOWN = "UNIT_UNKNOWN"
_WORDS = "|".join(sorted(SCALE_WORDS, key=len, reverse=True))
_CURRENCY = r"(?:(?:₹|rs\.?|inr|(?:indian\s+)?rupees?)(?:\s+in)?)"
_PATTERNS = [
    re.compile(
        rf"\b(?:in|amounts? (?:are )?in|figures? (?:are )?in)\s*{_CURRENCY}?\s*({_WORDS})\b",
        re.I,
    ),
    re.compile(rf"\b({_WORDS})\s+of\s+(?:indian\s+)?rupees\b", re.I),
    re.compile(rf"{_CURRENCY}\s*({_WORDS})\b", re.I),
]
_PLAIN_INR = re.compile(r"\(\s*in\s+(?:₹|rs\.?|inr)\s*\)", re.I)
_EXCEPT_SHARE = re.compile(r"except\s+(?:for\s+)?(?:per\s+)?share", re.I)


class UnitInfo(BaseModel):
    model_config = ConfigDict(frozen=True)

    unit_canonical: str = "INR"
    scale: Decimal | None
    source: str | None  # "caption" or "note"; None when unknown
    flag: str | None = None
    excludes_per_share: bool = False


def _scale_of(text: str) -> Decimal | None:
    for pattern in _PATTERNS:
        match = pattern.search(text)
        if match:
            return SCALE_WORDS[match.group(1).lower()]
    return Decimal(1) if _PLAIN_INR.search(text) else None


def detect_unit(caption_lines: Sequence[str], document_note: str | None = None) -> UnitInfo:
    """Look in the caption and the lines above the header first, then the document note."""
    for line in caption_lines:
        scale = _scale_of(line)
        if scale is not None:
            return UnitInfo(
                scale=scale,
                source="caption",
                excludes_per_share=bool(_EXCEPT_SHARE.search(line)),
            )
    if document_note:
        scale = _scale_of(document_note)
        if scale is not None:
            return UnitInfo(
                scale=scale,
                source="note",
                excludes_per_share=bool(_EXCEPT_SHARE.search(document_note)),
            )
    return UnitInfo(scale=None, source=None, flag=UNIT_UNKNOWN)
