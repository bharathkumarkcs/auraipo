"""Key financial indicators printed in a rating rationale (rule reader, Decimal only).

A rating rationale prints a short table of the issuer's figures, for example:

    Key Financial Indicators
    Consolidated Numbers
    As on / for the period ended March 31 2026 2025
    Reported profit after tax Rs crore 52.90 77.36

Each figure becomes one candidate with its period, scope and unit as printed, so it can be
compared with the same figure in the offer document. Only rows whose meaning is the same as an
offer-document field are read: "profit after tax" maps to `fin.pat`. Rows with another
definition (for example the agency's "operating income") are not mapped to a field, because the
two numbers would not be measuring the same thing. Nothing is converted or chosen here.
"""

from __future__ import annotations

import calendar
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

_MONTHS = {name.lower(): idx for idx, name in enumerate(calendar.month_name) if name}
_SECTION_RE = re.compile(r"key\s+financial\s+indicators", re.I)
_SECTION_END_RE = re.compile(r"any\s+other\s+information|annexure", re.I)
_SCOPE_RE = re.compile(r"\b(consolidated|standalone)\b", re.I)
_HEADER_RE = re.compile(
    r"period\s+ended\s+(?P<month>[A-Za-z]+)\s+(?P<day>\d{1,2}),?\s+(?P<years>(?:\d{4}\s*)+)$",
    re.I,
)
_NUMBER = r"\(?-?[\d,]+(?:\.\d+)?\)?"
_UNIT = r"(?:Rs\.?|INR|₹)\s*(?P<unit>crore|lakh|million)"
# Field key -> the printed row label. Only labels with the offer-document meaning are listed.
_ROWS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "fin.pat",
        re.compile(
            rf"^(?:reported\s+)?profit\s+after\s+tax\s+{_UNIT}\s+(?P<values>(?:{_NUMBER}\s*)+)$",
            re.I,
        ),
    ),
)


@dataclass(frozen=True)
class RatingFigure:
    """One printed figure: key, value as printed, unit, period, scope, page and the line."""

    key: str
    raw: str
    value: Decimal
    unit: str  # "INR crore" | "INR lakh" | "INR million"
    period_key: str  # FULL_YEAR:YYYY-MM-DD
    scope: str  # consolidated | standalone | ""
    page_index: int
    quote: str


def _decimal(raw: str) -> Decimal | None:
    text = raw.replace(",", "").strip()
    negative = text.startswith("(") and text.endswith(")")
    try:
        value = Decimal(text.strip("()"))
    except InvalidOperation:
        return None
    if not value.is_finite():
        return None
    return -value if negative else value


def _period_ends(match: re.Match[str]) -> list[date] | None:
    month = _MONTHS.get(match.group("month").lower())
    if month is None:
        return None
    day = int(match.group("day"))
    try:
        return [date(int(y), month, day) for y in match.group("years").split()]
    except ValueError:
        return None


def _section_lines(text: str) -> list[str] | None:
    lines = [line.strip() for line in text.splitlines()]
    start = next((i for i, line in enumerate(lines) if _SECTION_RE.search(line)), None)
    if start is None:
        return None
    section: list[str] = []
    for line in lines[start + 1 :]:
        if _SECTION_END_RE.search(line):
            break
        section.append(line)
    return section


def _figures_on_page(page_index: int, text: str) -> list[RatingFigure]:
    section = _section_lines(text)
    if section is None:
        return []
    scope, ends = "", None
    out: list[RatingFigure] = []
    for line in section:
        if ends is None and (found_scope := _SCOPE_RE.search(line)) and "numbers" in line.lower():
            scope = found_scope.group(1).lower()
        if header := _HEADER_RE.search(line):
            ends = _period_ends(header)
            continue
        if not ends:
            continue
        for key, pattern in _ROWS:
            row = pattern.match(line)
            if row is None:
                continue
            raws = row.group("values").split()
            if len(raws) != len(ends):  # a value per period, or the row is not read at all
                continue
            unit = f"INR {row.group('unit').lower()}"
            for raw, end in zip(raws, ends, strict=True):
                value = _decimal(raw)
                if value is None:
                    continue
                out.append(
                    RatingFigure(
                        key=key, raw=raw, value=value, unit=unit,
                        period_key=f"FULL_YEAR:{end.isoformat()}", scope=scope,
                        page_index=page_index, quote=line[:300],
                    )
                )  # fmt: skip
    return out


def read_key_financial_indicators(pages: Sequence[str]) -> list[RatingFigure]:
    """Every mapped figure of the first page that prints the key financial indicators table."""
    for page_index, text in enumerate(pages):
        figures = _figures_on_page(page_index, text)
        if figures:
            return figures
    return []
