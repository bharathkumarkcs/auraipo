"""A blind, deterministic second reader for the headline financial terms (text-line path).

Reader A builds tables from positioned words. This reader never sees them or their results: it reads
the plain page text line by line, takes the dates printed above the first term line as the column
order, and maps the last amounts on a term's line to those dates. It is then compared with Reader A
on the same page, key and period: equal values get `SECOND_READER_AGREE`; a different value gets
`SECOND_READER_DISAGREE`, confidence capped, and a disagreement record for the exception report.
No value is ever changed, replaced or dropped, and no reading is offered where Reader A has none.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from app.reading.numbers import parse_number
from app.reading.periods import header_dates

if TYPE_CHECKING:
    from app.reading.pipeline import ExtractedCandidate

AGREE = "SECOND_READER_AGREE"
DISAGREE = "SECOND_READER_DISAGREE"
DISAGREE_CONFIDENCE_CAP = Decimal("0.30")
MAX_HEADER_LINES = 40
MAX_DATES = 6

_PREFIX = r"^\s*(?:\(?[ivx]{1,4}\)|\(?[a-h]\)|\d{1,2}\.|[ivx]{1,4}\.|(?-i:[IVX]{1,4})\s)?\s*"
TERMS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "fin.revenue_from_operations",
        re.compile(_PREFIX + r"(?:total\s+)?revenue\s+from\s+operations?\b", re.I),
    ),
    ("fin.total_income", re.compile(_PREFIX + r"total\s+income\b", re.I)),
    (
        "fin.pat",
        re.compile(
            _PREFIX + r"(?:restated\s+)?(?:net\s+)?profit\s*(?:/\s*\(?loss\)?\s*)?"
            r"(?:after\s+tax|for\s+the\s+(?:year|period))\b",
            re.I,
        ),
    ),
    ("fin.net_worth", re.compile(_PREFIX + r"net\s*worth\b", re.I)),
    ("bs.total_equity", re.compile(_PREFIX + r"total\s+equity\b(?!\s+and)", re.I)),
    (
        "fin.cfo",
        re.compile(
            _PREFIX
            + r"net\s+cash\s+(?:flows?\s+)?(?:(?:generated|used|from|in|by|\(used\s+in\)|/)\s*)+"
            r"operating\s+activities",
            re.I,
        ),
    ),
    ("fin.eps_diluted", re.compile(_PREFIX + r"(?:restated\s+)?diluted\b", re.I)),
)
# Reader A key names that mean exactly the same value (fields/key_aliases.yaml)
SAME_AS = {"cf.net_cash_operating": "fin.cfo"}
_TOKEN = re.compile(r"\(?-?[\d,]*\d(?:\.\d+)?\)?")


@dataclass(frozen=True)
class Disagreement:
    key: str
    period_end: date | None
    page_index0: int
    first_value: Decimal | None
    second_value: Decimal


def _amounts(line: str) -> list[Decimal]:
    """Amounts on a line: decimals, comma-grouped or bracketed numbers (note numbers are
    skipped).
    """
    out: list[Decimal] = []
    for token in _TOKEN.findall(line):
        if not any(mark in token for mark in ".,(") and not token.startswith("-"):
            continue
        parsed = parse_number(token)
        if parsed is not None and parsed.value is not None and not parsed.is_percent:
            out.append(parsed.value)
    return out


def _column_dates(lines: Sequence[str], first_term: int) -> list[date]:
    """Header dates for the table whose first known row is `first_term`: the smallest window just
    above that row that gives one date per amount on it, so prose dates further up (a paragraph
    naming the years) never reorder the columns; else the whole window, as before."""
    columns = len(_amounts(lines[first_term]))
    top = max(0, first_term - MAX_HEADER_LINES)
    for start in range(first_term - 1, top - 1, -1):
        dates = header_dates("\n".join(lines[start:first_term]))
        if columns and len(dates) >= columns:
            return dates
    return header_dates("\n".join(lines[top:first_term]))


def read_page_terms(text: str) -> dict[tuple[str, date], Decimal]:
    """(key, period end) -> value from one page's text; the first reading of a key-period wins."""
    lines = text.split("\n")
    first_term = next((i for i, ln in enumerate(lines) if any(p.match(ln) for _, p in TERMS)), None)
    if first_term is None:
        return {}
    dates = _column_dates(lines, first_term)
    if not dates or len(dates) > MAX_DATES:
        return {}
    out: dict[tuple[str, date], Decimal] = {}
    for line in lines[first_term:]:
        key = next((k for k, p in TERMS if p.match(line)), None)
        if key is None:
            continue
        amounts = _amounts(line)
        if len(amounts) < len(dates):
            continue
        for end, value in zip(dates, amounts[-len(dates) :], strict=True):
            out.setdefault((key, end), value)
    return out


def apply_second_reader(
    candidates: Sequence[ExtractedCandidate], texts: Sequence[str]
) -> tuple[list[ExtractedCandidate], tuple[Disagreement, ...]]:
    """Flag Reader A's headline financial values that the second reader agrees or disagrees with."""
    wanted = {k for k, _ in TERMS}
    cache: dict[int, dict[tuple[str, date], Decimal]] = {}
    out: list[ExtractedCandidate] = []
    disagreements: list[Disagreement] = []
    for c in candidates:
        base = c.field_key.split("[", 1)[0]
        key = SAME_AS.get(base, base)
        usable = (
            c.kind == "financial"
            and key in wanted
            and c.period_end is not None
            and c.value_decimal is not None
            and 0 <= c.page_index0 < len(texts)
        )
        if not usable:
            out.append(c)
            continue
        assert c.period_end is not None and c.value_decimal is not None
        terms = cache.setdefault(c.page_index0, read_page_terms(texts[c.page_index0]))
        second = terms.get((key, c.period_end))
        if second is None:
            out.append(c)
        elif second == c.value_decimal:
            out.append(c.model_copy(update={"flags": (*c.flags, AGREE)}))
        else:
            out.append(
                c.model_copy(
                    update={
                        "flags": (*c.flags, DISAGREE),
                        "confidence": min(c.confidence, DISAGREE_CONFIDENCE_CAP),
                    }
                )
            )
            disagreements.append(
                Disagreement(key, c.period_end, c.page_index0, c.value_decimal, second)
            )
    return out, tuple(disagreements)
