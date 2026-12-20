"""Word-level helpers: fragment rejoining (Annex D.4 step 4) and line grouping (step 1)."""

from __future__ import annotations

import re
import statistics
from collections.abc import Sequence

from app.reading.types import Word

_NUM_LEFT = re.compile(r"^\(?[\d,.]+$")
_NUM_RIGHT = re.compile(r"^[\d,.]+\)?%?$")
_CLOSED_NUMBER = re.compile(r"^\d[\d,]*(?:\.\d+)?\)$")  # "52,438.5)"
_BRACKETED_NUMBER = re.compile(r"^\(\d[\d,]*(?:\.\d+)?\)$")  # "(536.60)"
LABEL_GAP_RATIO = 0.3  # of the single letter's width
NUMBER_GAP_RATIO = 0.6  # of the character width (Annex D.4 step 4)
LINE_TOLERANCE = 0.4  # of the median word height (Annex D.4 step 1)


def _char_width(word: Word) -> float:
    return word.width / max(len(word.text), 1)


def _join(a: Word, b: Word) -> Word:
    return Word(
        text=a.text + b.text,
        x0=min(a.x0, b.x0),
        x1=max(a.x1, b.x1),
        top=min(a.top, b.top),
        bottom=max(a.bottom, b.bottom),
        conf=a.conf,
    )


def _should_merge(a: Word, b: Word) -> bool:
    gap = b.x0 - a.x1
    if len(a.text) == 1 and a.text.isalpha() and b.text[:1].isalpha():
        return gap < LABEL_GAP_RATIO * a.width  # "T" + "otal"
    if _NUM_LEFT.match(a.text) and _NUM_RIGHT.match(b.text):
        return gap < NUMBER_GAP_RATIO * _char_width(a)  # "1" + "19.69"
    return False


def group_lines(words: Sequence[Word]) -> list[list[Word]]:
    """Group words into lines by vertical overlap; each line is sorted left to right."""
    if not words:
        return []
    tolerance = LINE_TOLERANCE * statistics.median(w.height for w in words)
    lines: list[list[Word]] = []
    centers: list[float] = []
    for word in sorted(words, key=lambda w: (w.center_y, w.x0)):
        if lines and abs(word.center_y - centers[-1]) <= tolerance:
            lines[-1].append(word)
            centers[-1] = statistics.fmean(w.center_y for w in lines[-1])
        else:
            lines.append([word])
            centers.append(word.center_y)
    return [sorted(line, key=lambda w: w.x0) for line in lines]


def _bracket_fix(line: list[Word]) -> list[Word]:
    """A lone "(" opens the next number on the line: join it with a ")"-ended number at any gap
    (cells printed "(" left, number right), or drop it when that number is already bracketed.
    """
    out: list[Word] = []
    skip = False
    for i, word in enumerate(line):
        if skip:
            skip = False
            continue
        nxt = line[i + 1] if i + 1 < len(line) else None
        if word.text == "(" and nxt is not None:
            if _CLOSED_NUMBER.match(nxt.text):
                out.append(_join(word, nxt))
                skip = True
                continue
            if _BRACKETED_NUMBER.match(nxt.text):
                continue
        out.append(word)
    return out


def merge_fragments(words: Sequence[Word]) -> list[Word]:
    """Rejoin letters and digits that the PDF printed as separate, touching words."""
    merged: list[Word] = []
    for raw_line in group_lines(words):
        line = _bracket_fix(raw_line)
        current = line[0]
        for word in line[1:]:
            if _should_merge(current, word):
                current = _join(current, word)
            else:
                merged.append(current)
                current = word
        merged.append(current)
    return merged
