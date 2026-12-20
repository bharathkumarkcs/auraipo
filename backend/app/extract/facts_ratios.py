"""RoNW, RoE and NAV per period from printed text (T4). Positions and printed structure only.

Two layouts are read:
- one row per period: a heading line (Return on Net Worth, Net Asset Value per Equity Share), then
  rows "<date> <value> [weight]" ("As on <date> <value>" for NAV);
- one row per ratio, a column per period, the periods named by the dates of the nearest
  "Particulars" header above the row. The header must carry exactly as many dates as the row has
  values, otherwise nothing is returned (a period is never guessed).
A printed [●] gives NOT_DISCLOSED. Keys are Annex A keys with the period end in brackets.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from app.extract.facts_common import (
    BLANK,
    FOUND,
    NOT_DISCLOSED,
    Fact,
    fact_unit,
    one_line,
)

MONTHS = {
    name: number
    for number, name in enumerate(
        ("january", "february", "march", "april", "may", "june", "july", "august", "september",
         "october", "november", "december"),
        start=1,
    )
}  # fmt: skip
_MONTH = "|".join(m.capitalize() for m in MONTHS)
_DATE = re.compile(rf"(?P<m>{_MONTH})\s+(?P<d>\d{{1,2}}),?\s+(?P<y>\d{{4}})")
_NUMBER = r"\(?-?\d[\d,]*\.\d+\)?"
_PERIOD_ROW = re.compile(
    rf"^(?:As\s+(?:on|at)\s+)?{_DATE.pattern}\s+(?P<value>{_NUMBER}|\[●\])(?P<rest>\W.*)?$"
)
_METRIC_ROW = re.compile(rf"^(?P<label>.*?\D)\s+(?P<values>(?:{_NUMBER}\s+)*{_NUMBER})\s*$")
_STOP = re.compile(r"^(Weighted|Notes?\b|After the completion|#|\*|\([a-z]\))", re.I)
MAX_BLOCK_LINES = 14
MAX_HEADER_LINES = 40

_HEADINGS = (
    (re.compile(r"Return on Net Worth|\bRoNW\b", re.I), "ratio.ronw_disclosed"),
    (re.compile(r"Net Asset Value|\bNAV\b", re.I), "ratio.nav_per_share_disclosed"),
)
_METRIC_LABELS = (
    (re.compile(r"^(?:Return on Net Worth|RoNW)\b", re.I), "ratio.ronw_disclosed"),
    (re.compile(r"^(?:Return on Equity|RoE)\b", re.I), "ratio.roe_disclosed"),
    (
        re.compile(r"^(?:Net Asset Value|NAV)\s+per\b", re.I),
        "ratio.nav_per_share_disclosed",
    ),
)


def _iso(match: re.Match[str]) -> str:
    return date(
        int(match.group("y")), MONTHS[match.group("m").lower()], int(match.group("d"))
    ).isoformat()


def _number(token: str) -> str:
    """'(3.25)' is negative; thousands commas are dropped; the value stays a string of digits."""
    negative = token.startswith("(") or token.startswith("-")
    digits = token.strip("()-").replace(",", "")
    return str(-Decimal(digits) if negative else Decimal(digits))


def _fact(key: str, period: str, raw: str, page: int, evidence: str) -> Fact:
    blank = raw == BLANK
    status = NOT_DISCLOSED if blank else FOUND
    return Fact(
        f"{key}[{period}]",
        None if blank else _number(raw),
        page,
        evidence[:160],
        status,
        unit=fact_unit(key, status),
        period=period,
    )


def _period_rows(lines: list[str], page: int) -> list[Fact]:
    facts: list[Fact] = []
    for index, line in enumerate(lines):
        key = next(
            (k for pattern, k in _HEADINGS if pattern.search(line) and len(line) < 140),
            None,
        )
        if key is None or _PERIOD_ROW.match(line.strip()):
            continue
        for row in lines[index + 1 : index + 1 + MAX_BLOCK_LINES]:
            text = row.strip()
            if _STOP.match(text):
                break
            match = _PERIOD_ROW.match(text)
            if match:
                facts.append(_fact(key, _iso(match), match.group("value"), page, text))
    return facts


def _header_dates(lines: list[str], row_index: int) -> list[str]:
    start = next(
        (i for i in range(row_index - 1, max(-1, row_index - MAX_HEADER_LINES), -1)
         if lines[i].strip().startswith("Particulars")),
        None,
    )  # fmt: skip
    if start is None:
        return []
    joined = one_line(" ".join(lines[start:row_index]))
    return [_iso(m) for m in _DATE.finditer(joined)]


def _metric_rows(lines: list[str], page: int) -> list[Fact]:
    facts: list[Fact] = []
    for index, line in enumerate(lines):
        row = _METRIC_ROW.match(one_line(line))
        key = next((k for p, k in _METRIC_LABELS if row and p.match(row.group("label"))), None)
        if row is None or key is None:
            continue
        values = row.group("values").split()
        periods = _header_dates(lines, index)
        if len(periods) == len(values):
            facts += [
                _fact(key, p, v, page, line.strip()) for p, v in zip(periods, values, strict=True)
            ]
    return facts


def extract_ratio_facts(pages: Sequence[str]) -> list[Fact]:
    facts: list[Fact] = []
    seen: set[str] = set()
    for page, text in enumerate(pages):
        lines = text.splitlines()
        for fact in (*_period_rows(lines, page), *_metric_rows(lines, page)):
            if fact.key not in seen:  # the first printing of a period wins
                seen.add(fact.key)
                facts.append(fact)
    return facts
