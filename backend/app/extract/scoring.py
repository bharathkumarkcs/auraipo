"""Score extractor candidates against gold rows. Exact Decimal equality, no tolerance, no float."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

from app.extract.financials import Candidate

_FY = re.compile(r"^(Q1 )?FY(\d{4})")
_ISO = re.compile(r"year to (\d{4}-\d{2}-\d{2})")
MISS_NOT_EXTRACTED = "NOT_EXTRACTED"
MISS_VALUE = "VALUE_DIFFERS"
MISS_NIL = "NIL_MISMATCH"


@dataclass(frozen=True)
class GoldRow:
    key: str
    value: str
    period_end: date | None
    page_index: int


@dataclass(frozen=True)
class Miss:
    key: str
    period_end: date | None
    page_index: int
    gold: str
    got: str
    reason: str


@dataclass(frozen=True)
class Score:
    total: int
    hits: int
    by_key: dict[str, tuple[int, int]]
    by_period: dict[date | None, tuple[int, int]]
    misses: tuple[Miss, ...]


def gold_period_end(label: str) -> date | None:
    """Period end from a gold period label: 'Q1 FY2027' is the quarter to 30 June 2026."""
    iso = _ISO.search(label)
    if iso:
        return date.fromisoformat(iso.group(1))
    match = _FY.match(label)
    if not match:
        return None
    year = int(match.group(2))
    return date(year - 1, 6, 30) if match.group(1) else date(year, 3, 31)


def _decimal(text: str) -> Decimal | None:
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _judge(row: GoldRow, found: Candidate | None) -> tuple[bool, str, str]:
    if found is None:
        return False, MISS_NOT_EXTRACTED, ""
    got = "NIL" if found.is_nil else ("missing" if found.value is None else str(found.value))
    if row.value.upper() == "NIL":
        return found.is_nil, MISS_NIL, got
    return (
        (found.value is not None and found.value == _decimal(row.value)),
        MISS_VALUE,
        got,
    )


def score(gold: Sequence[GoldRow], candidates: Sequence[Candidate]) -> Score:
    index = {(c.key, c.period_end, c.page_index): c for c in candidates}
    by_key: dict[str, list[int]] = {}
    by_period: dict[date | None, list[int]] = {}
    misses: list[Miss] = []
    hits = 0
    for row in gold:
        ok, reason, got = _judge(row, index.get((row.key, row.period_end, row.page_index)))
        hits += int(ok)
        for table, name in ((by_key, row.key), (by_period, row.period_end)):
            tally = table.setdefault(name, [0, 0])  # type: ignore[arg-type]
            tally[0] += int(ok)
            tally[1] += 1
        if not ok:
            misses.append(Miss(row.key, row.period_end, row.page_index, row.value, got, reason))
    return Score(
        total=len(gold),
        hits=hits,
        by_key={k: (v[0], v[1]) for k, v in by_key.items()},
        by_period={k: (v[0], v[1]) for k, v in by_period.items()},
        misses=tuple(misses),
    )
