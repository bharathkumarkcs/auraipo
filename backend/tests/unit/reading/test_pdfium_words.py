"""Word boxes from pdfium characters, used when pdfplumber cannot read a page (SYNTHETIC)."""

from __future__ import annotations

import pytest
from app.reading.pdfium_words import chars_to_words

pytestmark = pytest.mark.unit

HEIGHT = 800.0


def _chars(
    text: str, left: float, bottom: float, width: float = 5.0
) -> list[tuple[str, float, float, float, float]]:
    out = []
    x = left
    for ch in text:
        out.append((ch, x, bottom, x + width, bottom + 10))
        x += width
    return out


def test_spaces_split_words_and_boxes_use_top_left_origin() -> None:
    chars = _chars("Total income 1,250.00", 50, 700)
    words = chars_to_words(chars, HEIGHT)
    assert [w.text for w in words] == ["Total", "income", "1,250.00"]
    assert words[0].x0 == 50 and words[0].top == pytest.approx(HEIGHT - 710)
    assert words[0].bottom == pytest.approx(HEIGHT - 700)


def test_a_wide_gap_or_a_new_line_ends_a_word() -> None:
    chars = _chars("Revenue", 50, 700) + _chars("10.00", 300, 700) + _chars("Next", 50, 680)
    words = chars_to_words(chars, HEIGHT)
    assert [w.text for w in words] == ["Revenue", "10.00", "Next"]


def test_control_characters_and_empty_boxes_are_skipped() -> None:
    chars = [("\r", 0, 0, 0, 0), ("\n", 0, 0, 0, 0)] + _chars("ok", 10, 10)
    assert [w.text for w in chars_to_words(chars, HEIGHT)] == ["ok"]
