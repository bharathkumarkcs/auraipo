"""Per-share earnings read from page text in the two layouts a table reader loses.

SEBI requires basic and diluted EPS in several places: the restated profit and loss (read by the
table reader), the "Basis for Issue Price" table (one row per period, one column per measure) and
the accounting-ratio table (one row per measure, one column per period, labels and headers wrapped
over several lines). This module reads the last two from the page text. Rules only, no AI, no
company name. A value is returned only when the number of printed values equals the number of period
headers; anything else is left to the reviewer, never guessed.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.reading.periods import parse_period
from app.reading.types import PeriodKind

EPS_BASIC = "fin.eps_basic"
EPS_DILUTED = "fin.eps_diluted"
_AMOUNT = r"\(?-?\d[\d,]*\.\d{1,2}\)?"
_AMOUNT_RE = re.compile(_AMOUNT)
_HEADER_SCAN_LINES = 3
_ROW_SCAN_LINES = 14
_MAX_PENDING_LINES = 3
_YEAR_END = (3, 31)
_STUB_WORDS = re.compile(r"\bstub\b|\b(?:three|six|nine|\d+)\s+months?\b", re.I)
_DATE = re.compile(
    r"(?:January|February|March|April|May|June|July|August|September|October|November|December)"
    r"\s+\d{1,2}\s*,?\s*(?:19|20)\d{2}",
    re.I,
)
# Layout 1: "Period  Basic EPS (in ₹)  Diluted EPS (in ₹)  Weights"
_HEADER = re.compile(r"\b(basic|diluted)\s+eps\b|\beps\s+(basic|diluted)\b", re.I)
_PERIOD_ROW = re.compile(rf"^(?P<label>.*?\S)\s+(?P<a>{_AMOUNT})\s+(?P<b>{_AMOUNT})(?:\s+\d+)?\s*$")
# Layout 2: a row (label may wrap onto the next line) ending in one value per period column.
_MERGED = r"basic\s*(?:and\s+|/\s*|&\s*)diluted"
_ROW_LABELS: tuple[tuple[tuple[str, ...], re.Pattern[str]], ...] = (
    (
        (EPS_BASIC, EPS_DILUTED),
        re.compile(rf"{_MERGED}\s+(?:earnings|eps)[^\d\n]*(?:\n[^\d\n]*)?", re.I),
    ),
    ((EPS_BASIC,), re.compile(r"basic\s+(?:eps|earnings)[^\d\n]*(?:\n[^\d\n]*)?", re.I)),
    ((EPS_DILUTED,), re.compile(r"diluted\s+(?:eps|earnings)[^\d\n]*(?:\n[^\d\n]*)?", re.I)),
)


@dataclass(frozen=True)
class EpsReading:
    key: str
    value: Decimal
    period_end: date
    kind: PeriodKind
    page_index: int
    excerpt: str


def _amount(token: str) -> Decimal:
    negative = token.startswith("(") or token.lstrip("(").startswith("-")
    value = Decimal(token.strip("()-").replace(",", ""))
    return -value if negative else value


def _kind(chunk: str, period_end: date) -> PeriodKind:
    if _STUB_WORDS.search(chunk) or (period_end.month, period_end.day) != _YEAR_END:
        return PeriodKind.STUB if not re.search(r"\byear\b", chunk, re.I) else PeriodKind.FULL_YEAR
    return PeriodKind.FULL_YEAR


def _one_line(text: str) -> str:
    return " ".join(text.split())


def _period_of(label: str) -> tuple[date, PeriodKind] | None:
    period_end, kind = parse_period(label)
    if period_end is None:
        return None
    return period_end, _kind(label, period_end) if kind is PeriodKind.STUB else kind


def _measure_order(header: str) -> list[str]:
    found = [(m.start(), (m.group(1) or m.group(2)).lower()) for m in _HEADER.finditer(header)]
    return [EPS_BASIC if name == "basic" else EPS_DILUTED for _, name in sorted(found)]


def _issue_price_layout(lines: Sequence[str], page_index: int) -> list[EpsReading]:
    out: list[EpsReading] = []
    for start, line in enumerate(lines):
        header = " ".join(lines[start : start + 2])
        order = _measure_order(header) if _HEADER.search(line) else []
        if len(order) != 2:
            continue
        pending: list[str] = []
        for text in lines[start + 1 : start + 1 + _ROW_SCAN_LINES]:
            row = _PERIOD_ROW.match(text.strip())
            if row is None:
                pending = [*pending, text.strip()][-_MAX_PENDING_LINES:] if text.strip() else []
                continue
            label = _one_line(" ".join([*pending, row.group("label")]))
            pending = []
            period = _period_of(label)
            if period is None:
                continue
            for key, token in zip(order, (row.group("a"), row.group("b")), strict=True):
                out.append(
                    EpsReading(
                        key, _amount(token), period[0], period[1], page_index, _one_line(text)
                    )
                )
    return out


def _header_periods(text: str) -> list[tuple[date, PeriodKind]]:
    """Period columns named above a row: one entry per printed date, in order."""
    flat = _one_line(text)
    periods: list[tuple[date, PeriodKind]] = []
    previous_end = 0
    for match in _DATE.finditer(flat):
        chunk = flat[previous_end : match.end()]
        previous_end = match.end()
        period = _period_of(chunk)
        if period is not None:
            periods.append(period)
    return periods


def _ratio_layout(text: str, page_index: int) -> list[EpsReading]:
    out: list[EpsReading] = []
    for keys, label in _ROW_LABELS:
        for match in label.finditer(text):
            tail = text[match.end() : match.end() + 120].split("\n", 1)[0]
            values = _AMOUNT_RE.findall(tail)
            if len(values) < 2 or re.sub(rf"(?:\s|{_AMOUNT})", "", tail):
                continue
            head = text[: match.start()]
            block = head[max(head.lower().rfind("particulars"), 0) :]
            periods = _header_periods(block)
            if len(periods) != len(values):
                continue
            for key in keys:
                for token, (period_end, kind) in zip(values, periods, strict=True):
                    out.append(
                        EpsReading(
                            key,
                            _amount(token),
                            period_end,
                            kind,
                            page_index,
                            _one_line(match.group(0) + " " + tail),
                        )
                    )
        if out and len(keys) == 2:
            break  # a merged row already gave both measures
    return out


def eps_from_page(text: str, page_index: int) -> list[EpsReading]:
    """Every per-share reading the page prints in either layout (empty when none is clear)."""
    lines = [line for line in text.splitlines() if line.strip()]
    return _issue_price_layout(lines, page_index) + _ratio_layout(text, page_index)
