"""Cell-level citation check: does the cited table cell really hold the value for that period?

Independent of the extractor's own column logic. For every financial value the tool cites, the
check reads the PDF words again and:
1. takes the words on the cited row (the row box on the cited page);
2. finds the column header for the value's period above that row: the period's year printed with
   its month (or "Fiscal"/"FY" for a year ending in March);
3. takes the number printed on the row nearest that header, horizontally;
4. compares that printed number with the value the tool reported.

Outcomes: CORRECT (same printed number), WRONG (another number sits under that header), and
UNCHECKED (no header for the period could be found above the row, so the cell is not judged).
Nil cells (printed dash) are compared as nil.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from app.extract.financials import Candidate
from app.reading.types import Word

CORRECT = "CORRECT"
WRONG = "WRONG"
UNCHECKED = "UNCHECKED"

_MONTHS = (
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
)  # fmt: skip
_DASHES = {"-", "–", "—", "−", "nil", "Nil", "NIL"}
_NUMBER = re.compile(r"^\(?-?[\d,]*\d(?:\.\d+)?\)?$")
HEADER_SEARCH_POINTS = 900.0  # whole page above the row: the nearest period header wins
ROW_SLACK_POINTS = 2.0
FRAGMENT_GAP_POINTS = 0.8  # touching pieces of one number
PHRASE_GAP_POINTS = 14.0  # wider than a word space: a new header phrase
HEADER_LINE_REACH_POINTS = 30.0  # header phrase lines above a year word


@dataclass(frozen=True)
class CellResult:
    key: str
    page: int
    period_end: date | None
    reported: str
    printed: str | None
    outcome: str


def _clean(text: str) -> str:
    return text.strip().strip("*#^").replace("\u2212", "-")


def _as_number(text: str) -> Decimal | None:
    token = _clean(text)
    if not _NUMBER.match(token):
        return None
    negative = token.startswith("(") and token.endswith(")")
    try:
        value = Decimal(token.strip("()").replace(",", ""))
    except InvalidOperation:
        return None
    return -value if negative else value


def _centre(word: Word) -> float:
    return (word.x0 + word.x1) / 2


def _year_tokens(end: date) -> set[str]:
    year = str(end.year)
    return {
        year,
        year + ",",
        f"FY{year[2:]}",
        f"FY{year}",
        f"FY{year[2:]},",
        f"'{year[2:]}",
    }


def _header_x(words: Sequence[Word], row_top: float, end: date) -> float | None:
    """x-centre of the header naming `end`, nearest above the row; None when not found."""
    month = _MONTHS[end.month - 1]
    years = _year_tokens(end)
    above = [w for w in words if row_top - HEADER_SEARCH_POINTS <= w.top < row_top - 1]
    best: tuple[float, float] | None = None
    for word in above:
        if _clean(word.text) not in years and word.text not in years:
            continue
        if _names_period(above, word, month, end):
            distance = row_top - word.top
            if best is None or distance < best[0]:
                best = (distance, _centre(word))
    return None if best is None else best[1]


def _phrases(line: Sequence[Word]) -> list[list[Word]]:
    """Split one printed line into phrases at horizontal gaps wider than a word space."""
    ordered = sorted(line, key=lambda w: w.x0)
    groups: list[list[Word]] = []
    for word in ordered:
        if groups and word.x0 - groups[-1][-1].x1 <= PHRASE_GAP_POINTS:
            groups[-1].append(word)
        else:
            groups.append([word])
    return groups


def _month_of(words: Iterable[Word]) -> str | None:
    found = [_clean(w.text).lower().strip(",") for w in words]
    months = [m for m in found if m in _MONTHS]
    if months:
        return months[-1]
    if {"fiscal", "fy", "financial"} & set(found):
        return "fiscal"
    return None


def _names_period(above: Sequence[Word], year: Word, month: str, end: date) -> bool:
    """The year word belongs to `end`: the month printed right before it on its own line
    ("June 30, 2026"), else the month in the header phrase just above whose span covers it.
    "Fiscal"/"FY" stands for a year ending in March."""
    if _clean(year.text).upper().startswith("FY"):
        return end.month == 3
    same_line = [w for w in above if abs(w.top - year.top) <= 2 and w.x1 <= year.x0 + 1]
    phrase = next(
        (g for g in reversed(_phrases(same_line)) if year.x0 - g[-1].x1 <= 8), None
    )
    own = _month_of(phrase) if phrase else None
    if own is None:
        lines: dict[int, list[Word]] = {}
        for w in above:
            if 2 < year.top - w.top <= HEADER_LINE_REACH_POINTS:
                lines.setdefault(round(w.top), []).append(w)
        for top in sorted(lines, reverse=True):
            for group in _phrases(lines[top]):
                covers = group[0].x0 - 12 <= _centre(year) <= group[-1].x1 + 12
                if covers and (own := _month_of(group)) is not None:
                    break
            if own is not None:
                break
    if own is None:
        return False
    return own == month or (own == "fiscal" and end.month == 3)


def _join_fragments(words: Sequence[Word]) -> list[Word]:
    """Join pieces of one printed number that the PDF stores as touching words ("1" "19.69")."""
    joined: list[Word] = []
    for word in sorted(words, key=lambda w: (round(w.top), w.x0)):
        prev = joined[-1] if joined else None
        if (
            prev is not None
            and abs(prev.top - word.top) <= 1.5
            and 0 <= word.x0 - prev.x1 <= FRAGMENT_GAP_POINTS
            and re.fullmatch(r"[\d,.()-]+", prev.text)
            and re.fullmatch(r"[\d,.()-]+", word.text)
        ):
            joined[-1] = Word(
                text=prev.text + word.text,
                x0=prev.x0,
                x1=word.x1,
                top=prev.top,
                bottom=max(prev.bottom, word.bottom),
            )
        else:
            joined.append(word)
    return joined


def check_cell(candidate: Candidate, words: Sequence[Word]) -> CellResult:
    reported = "NIL" if candidate.is_nil else str(candidate.value)
    base = CellResult(
        candidate.key,
        candidate.page_index,
        candidate.period_end,
        reported,
        None,
        UNCHECKED,
    )
    if candidate.bbox is None or candidate.period_end is None:
        return base
    _, top, _, bottom = (float(v) for v in candidate.bbox)
    header = _header_x(words, top, candidate.period_end)
    if header is None:
        return base
    band = [
        w
        for w in words
        if top - ROW_SLACK_POINTS <= (w.top + w.bottom) / 2 <= bottom + ROW_SLACK_POINTS
    ]
    on_row = [
        w
        for w in _join_fragments(band)
        if _as_number(w.text) is not None or _clean(w.text) in _DASHES
    ]
    if not on_row:
        return base
    nearest = min(on_row, key=lambda w: abs(_centre(w) - header))
    printed = _clean(nearest.text)
    if candidate.is_nil:
        ok = printed in _DASHES
    else:
        ok = _as_number(printed) == candidate.value
    return CellResult(
        candidate.key,
        candidate.page_index,
        candidate.period_end,
        reported,
        printed,
        CORRECT if ok else WRONG,
    )


def check_cells(
    candidates: Iterable[Candidate], words_by_page: dict[int, list[Word]]
) -> list[CellResult]:
    results = []
    for candidate in candidates:
        if not candidate.cell:
            continue
        results.append(
            check_cell(candidate, words_by_page.get(candidate.page_index, []))
        )
    return results
