"""Period parsing for table column headers (Annex D.4 step 6)."""

from __future__ import annotations

import re
from datetime import date

from app.reading.types import PeriodKind

_MONTHS = {
    m: i
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        1,
    )
}
_ABBREVIATIONS = {name[:3]: number for name, number in _MONTHS.items()} | {"sept": 9}
_MONTH_ALT = "|".join([*_MONTHS, "sept", *_ABBREVIATIONS])  # full names first, then abbreviations
_YEAR4 = r"(?:19|20)\d{2}"
# Month first: "March 31, 2026", "March* 31, 2026", "Mar 31*, 2026".
_DATE = re.compile(
    rf"\b(?P<m>{_MONTH_ALT})\.?\*?\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\*?\s*,?\s*(?P<y>{_YEAR4})\b",
    re.I,
)
# Day first, with or without an ordinal suffix: "31st March 2026", "31 March, 2025", "31 Mar 2025".
_DAY_FIRST = re.compile(
    rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?P<m>{_MONTH_ALT})\.?\*?\s*,?\s*(?P<y>{_YEAR4})\b",
    re.I,
)
# Hyphen or slash form as annual reports print it: "31-Mar-26", "30/Jun/2026".
_HYPHEN = re.compile(
    rf"(?<![\w.])(?P<d>\d{{1,2}})[-/](?P<m>{_MONTH_ALT})\.?[-/](?P<y>{_YEAR4}|\d{{2}})(?![\w.])",
    re.I,
)
# Numeric day-month-year as Indian filings print it: 31-03-2025, 31.03.2025, 31/03/25.
_NUMERIC = re.compile(r"(?<![\d/.-])(\d{1,2})[-./](\d{1,2})[-./]((?:19|20)\d{2}|\d{2})(?![\d/.-])")
_DATE_PATTERNS = (_DATE, _DAY_FIRST, _HYPHEN)
_FY = re.compile(
    r"\b(?:FY|F\.Y\.|fiscal(?: year)?|financial\s+year)"
    r"\s*'?\s*((?:19|20)?\d{2})(?:\s*[-–/]\s*(\d{2,4}))?\b",
    re.I,
)
_STUB = re.compile(r"\b(?:three|six|nine|\d+)\s+months?\b|\bperiod\b|\bquarter\b|\bstub\b", re.I)
_YEAR = re.compile(r"\byear\b|\bfiscal\b|\bFY\b", re.I)
_POINT = re.compile(r"\bas\s+(?:at|on)\b", re.I)


def _end_year(first: str, second: str | None) -> int:
    if second:
        return (
            int(second)
            if len(second) == 4
            else (int(first[:2] if len(first) == 4 else "20") * 100 + int(second))
        )
    return int(first) if len(first) == 4 else 2000 + int(first)


_RANGE_JOIN = re.compile(r"^\s*(?:-|–|—|to)\s*$", re.I)


def _month_number(name: str) -> int:
    key = name.lower()
    return _MONTHS.get(key) or _ABBREVIATIONS[key[:3]]


def _full_year(year: str) -> int:
    return int(year) if len(year) == 4 else 2000 + int(year)


def _named_date(match: re.Match[str]) -> date | None:
    try:
        return date(_full_year(match["y"]), _month_number(match["m"]), int(match["d"]))
    except ValueError:
        return None


def _range_end(text: str) -> re.Match[str] | None:
    """In "April 01, 2026 - June 30, 2026" the period ends on the second date: return its match."""
    for pattern in _DATE_PATTERNS:
        found = list(pattern.finditer(text))
        for first, second in zip(found, found[1:], strict=False):
            if _RANGE_JOIN.match(text[first.end() : second.start()]):
                return second
    return None


def _numeric_date(match: re.Match[str]) -> date | None:
    try:
        return date(_full_year(match.group(3)), int(match.group(2)), int(match.group(1)))
    except ValueError:
        return None


def _period_end(text: str) -> date | None:
    match = _range_end(text) or next((m for p in _DATE_PATTERNS if (m := p.search(text))), None)
    if match:
        return _named_date(match)
    numeric = _NUMERIC.search(text)
    if numeric:
        return _numeric_date(numeric)
    fy = _FY.search(text)
    return date(_end_year(fy.group(1), fy.group(2)), 3, 31) if fy else None


def parse_period(text: str) -> tuple[date | None, PeriodKind]:
    """Return (period_end, kind) from a joined column header, or (None, UNKNOWN)."""
    period_end = _period_end(text)
    if period_end is None:
        return None, PeriodKind.UNKNOWN
    if _POINT.search(text):
        return period_end, PeriodKind.POINT
    if _STUB.search(text) and not re.search(r"\byear\s+ended\b", text, re.I):
        return period_end, PeriodKind.STUB
    if _YEAR.search(text) or _FY.search(text):
        return period_end, PeriodKind.FULL_YEAR
    return period_end, PeriodKind.UNKNOWN


def _key(match: re.Match[str]) -> str:
    return match.group(0).lower().replace(" ", "")


def distinct_dates(text: str) -> int:
    """How many different calendar dates a header names (more than one: it ran into a neighbour)."""
    found = {_key(m) for p in _DATE_PATTERNS for m in p.finditer(text)}
    ends = _range_end(text)
    if ends is not None:  # a range names one period: keep only its end
        found -= {
            _key(m)
            for p in _DATE_PATTERNS
            for m in p.finditer(text)
            if m.end() <= ends.start() and _RANGE_JOIN.match(text[m.end() : ends.start()])
        }
    found |= {m.group(0) for m in _NUMERIC.finditer(text)}
    return len(found)


def dates_in_order(text: str) -> list[date]:
    """Every calendar date the text names, left to right, each once (a second reader's header)."""
    hits: list[tuple[int, date]] = []
    taken: list[tuple[int, int]] = []
    for pattern in _DATE_PATTERNS:
        for m in pattern.finditer(text):
            if any(m.start() < end and start < m.end() for start, end in taken):
                continue
            found = _named_date(m)
            if found is not None:
                hits.append((m.start(), found))
                taken.append((m.start(), m.end()))
    for m in _NUMERIC.finditer(text):
        if any(m.start() < end and start < m.end() for start, end in taken):
            continue
        found = _numeric_date(m)
        if found is not None:
            hits.append((m.start(), found))
    out: list[date] = []
    for _, found in sorted(hits, key=lambda h: h[0]):
        if found not in out:
            out.append(found)
    return out


_SPLIT_MONTHS = (
    "january|february|march|april|may|june|july|august|september|october|november|december|"
    "jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec"
)
_SPLIT_MONTH_NUMBER = {
    name: i + 1
    for i, names in enumerate(
        (
            ("january", "jan"), ("february", "feb"), ("march", "mar"), ("april", "apr"),
            ("may",), ("june", "jun"), ("july", "jul"), ("august", "aug"),
            ("september", "sept", "sep"), ("october", "oct"), ("november", "nov"),
            ("december", "dec"),
        )
    )
    for name in names
}  # fmt: skip
_SPLIT_MONTH_DAY = re.compile(rf"\b({_SPLIT_MONTHS})\.?\s+(\d{{1,2}})\b(?!\s*,?\s*\d{{4}})", re.I)
_SPLIT_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})\s+({_SPLIT_MONTHS})\b(?!\s*,?\s*\d{{4}})", re.I)
_SPLIT_YEAR_LINE = re.compile(r"^\s*(?:(?:19|20)\d{2}\s*){2,}$")


def split_header_dates(window: str) -> list[date]:
    """A header printed as month-day groups on one line and the years on a later line
    ("As at September 30, As of March 31," / "2026 2025 2026 2025 2024"). The years are cut into
    runs where a year goes up again; one run per month-day group, else nothing."""
    lines = window.split("\n")
    for at in range(len(lines) - 1, 0, -1):
        if not _SPLIT_YEAR_LINE.match(lines[at]):
            continue
        groups: list[tuple[int, int]] = []
        for line in lines[:at]:
            found = [
                (m.start(), _SPLIT_MONTH_NUMBER[m.group(1).lower()], int(m.group(2)))
                for m in _SPLIT_MONTH_DAY.finditer(line)
            ]
            found += [(m.start(), _SPLIT_MONTH_NUMBER[m.group(2).lower()], int(m.group(1)))
                      for m in _SPLIT_DAY_MONTH.finditer(line)]  # fmt: skip
            if found:
                groups = [(month, day) for _, month, day in sorted(found)]
        years = [int(y) for y in re.findall(r"\d{4}", lines[at])]
        runs: list[list[int]] = [[years[0]]]
        for year in years[1:]:
            if year >= runs[-1][-1]:
                runs.append([year])
            else:
                runs[-1].append(year)
        if not groups or len(runs) != len(groups):
            return []
        try:
            return [date(y, m, d) for (m, d), run in zip(groups, runs, strict=True) for y in run]
        except ValueError:
            return []
    return []


def header_dates(window: str) -> list[date]:
    """Column dates of a header, newest first as printed: the longest of the plain reading, the
    split month-day/year reading, and the two joined where they meet ("period ended June 30, 2026"
    then "year ended March 31," over "2026 2025 2024" gives four dates, not two or three).
    """
    plain = dates_in_order(window)
    split = split_header_dates(window)
    joined: list[date] = []
    if plain and split and split[0] in plain:
        joined = plain[: plain.index(split[0])] + split
    return max((plain, split, joined), key=len)
