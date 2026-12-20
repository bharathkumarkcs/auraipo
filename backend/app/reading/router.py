"""Page router (Annex D.3): DIGITAL, OCR, UNREADABLE or BLANK from cheap page metrics."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

MIN_CHARS = 40
IMAGE_AREA_FOR_OCR = 0.5
BAD_CHAR_RATIO = 0.05
SINGLE_CHAR_WORD_RATIO = 0.35
MIN_WORDS_FOR_SINGLE_CHAR_RULE = 20


class PageClass(StrEnum):
    DIGITAL = "DIGITAL"
    OCR = "OCR"
    UNREADABLE = "UNREADABLE"
    BLANK = "BLANK"


class PageMetrics(BaseModel):
    model_config = ConfigDict(frozen=True)

    chars: int
    alphabetic_ratio: float
    replacement_or_pua_ratio: float
    single_char_word_ratio: float
    words: int
    image_area: float


def _is_bad(ch: str) -> bool:
    code = ord(ch)
    return ch == "�" or 0xE000 <= code <= 0xF8FF or 0xF0000 <= code <= 0x10FFFF


def metrics_from_text(text: str, image_area: float) -> PageMetrics:
    # single_char_word_ratio counts one-LETTER words only (ADR 0038): digits, signs and brackets
    # are single tokens in every numeric table and say nothing about a broken font map.
    stripped = text.strip()
    chars = len(stripped)
    words = stripped.split()
    return PageMetrics(
        chars=chars,
        alphabetic_ratio=(sum(c.isalpha() for c in stripped) / chars) if chars else 0.0,
        replacement_or_pua_ratio=((sum(_is_bad(c) for c in stripped) / chars) if chars else 0.0),
        single_char_word_ratio=(
            (sum(len(w) == 1 and w.isalpha() for w in words) / len(words)) if words else 0.0
        ),
        words=len(words),
        image_area=image_area,
    )


def classify_page(metrics: PageMetrics, *, is_blank: bool = False) -> PageClass:
    """Rules of D.3. `is_blank` comes from a low-resolution render (no dark pixel)."""
    if metrics.chars == 0 and is_blank:
        return PageClass.BLANK
    if metrics.chars < MIN_CHARS and metrics.image_area > IMAGE_AREA_FOR_OCR:
        return PageClass.OCR
    if metrics.replacement_or_pua_ratio > BAD_CHAR_RATIO:
        return PageClass.OCR
    if (
        metrics.words >= MIN_WORDS_FOR_SINGLE_CHAR_RULE
        and metrics.single_char_word_ratio > SINGLE_CHAR_WORD_RATIO
    ):
        return PageClass.OCR
    if metrics.chars == 0:
        return PageClass.UNREADABLE
    return PageClass.DIGITAL
