"""Numeric hallucination guard (Spec 11.3, Annex D.16).

Every numeric token in an AI_DRAFT sentence must equal a FACT or CALC attached to that sentence,
after the same canonical conversion and rounding to the stated display precision. No x10 or x0.1
tolerance. Years and dates are matched against the deal's period fields. Unmatched token means the
sentence is rejected with NUMERIC_UNSUPPORTED.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, ConfigDict

from app.trust.numbers import NumToken, find_numbers

NUMERIC_UNSUPPORTED = "NUMERIC_UNSUPPORTED"
UNKNOWN_FACT_ID = "UNKNOWN_FACT_ID"

_WORDS: dict[str, Decimal] = {
    **{
        w: Decimal(i)
        for i, w in enumerate(
            [
                "one",
                "two",
                "three",
                "four",
                "five",
                "six",
                "seven",
                "eight",
                "nine",
                "ten",
            ],
            1,
        )
    },
    "half": Decimal("0.5"),
    "halved": Decimal("0.5"),
    "double": Decimal(2),
    "doubled": Decimal(2),
    "triple": Decimal(3),
    "tripled": Decimal(3),
    "quarter": Decimal("0.25"),
}
_WORD_RE = re.compile(r"\b(" + "|".join(_WORDS) + r")\b", re.IGNORECASE)
_PLACEHOLDER = re.compile(
    r"\{(?:FACT|CALC)[:\w-]*[^}]*\}|\[(?:FACT|CALC)[^\]]*\]|\b(?:fld|calc|fact|ev)-[\w-]+\b",
    re.IGNORECASE,
)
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
_MONTH_RE = "|".join(_MONTHS)
_DMY = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_RE})[,]?\s+((?:19|20)\d{{2}})\b", re.I
)
_MDY = re.compile(rf"\b({_MONTH_RE})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+((?:19|20)\d{{2}})\b", re.I)
_FY = re.compile(r"\b(?:FY|F\.Y\.)\s?'?(\d{4}|\d{2})(?:\s*[-–/]\s*(\d{4}|\d{2}))?\b", re.I)
_YEAR = re.compile(r"\b((?:19|20)\d{2})\b")


class Fact(BaseModel):
    """A FACT or CALC of this deal. `value` is canonical (base units)."""

    model_config = ConfigDict(frozen=True)

    id: str
    value: Decimal
    display_scale: Decimal = Decimal(1)  # for example 10_000_000 when shown in crore
    precision: int | None = None  # decimals allowed when displayed
    is_ratio: bool = False  # a ratio may be written as a percentage


class Periods(BaseModel):
    model_config = ConfigDict(frozen=True)

    years: frozenset[int] = frozenset()
    dates: frozenset[date] = frozenset()


class GuardResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    ok: bool
    reason: str | None = None
    unsupported: tuple[str, ...] = ()


class _Cleaned(BaseModel):
    text: str
    unsupported: tuple[str, ...]


def check_sentence(
    sentence: str,
    attached: Sequence[Fact],
    periods: Periods,
    known_ids: Iterable[str] | None = None,
    allowed_words: frozenset[str] = frozenset(),
) -> GuardResult:
    """Validate one AI_DRAFT sentence against its attached facts."""
    if known_ids is not None:
        known = set(known_ids)
        if any(fact.id not in known for fact in attached):
            return GuardResult(ok=False, reason=UNKNOWN_FACT_ID)
    stripped = _PLACEHOLDER.sub(" ", sentence)
    cleaned = _strip_periods(stripped, periods)
    bad = list(cleaned.unsupported)
    for token in find_numbers(cleaned.text):
        if not _token_supported(token, attached):
            bad.append(token.raw)
    for match in _WORD_RE.finditer(cleaned.text):
        word = match.group(1).lower()
        if word not in allowed_words and not _word_supported(_WORDS[word], attached):
            bad.append(match.group(1))
    if bad:
        return GuardResult(ok=False, reason=NUMERIC_UNSUPPORTED, unsupported=tuple(bad))
    return GuardResult(ok=True)


def _strip_periods(text: str, periods: Periods) -> _Cleaned:
    """Remove dates, FY labels and years (checked against periods) so digits count once."""
    bad: list[str] = []

    def dmy(m: re.Match[str]) -> str:
        if not _date_ok(int(m.group(1)), m.group(2), int(m.group(3)), periods):
            bad.append(m.group(0))
        return " "

    def mdy(m: re.Match[str]) -> str:
        if not _date_ok(int(m.group(2)), m.group(1), int(m.group(3)), periods):
            bad.append(m.group(0))
        return " "

    def fy(m: re.Match[str]) -> str:
        years = [_full_year(g) for g in m.groups() if g]
        if any(y not in periods.years for y in years):
            bad.append(m.group(0))
        return " "

    def year(m: re.Match[str]) -> str:
        if int(m.group(1)) not in periods.years:
            bad.append(m.group(0))
        return " "

    text = _DMY.sub(dmy, text)
    text = _MDY.sub(mdy, text)
    text = _FY.sub(fy, text)
    text = _YEAR.sub(year, text)
    return _Cleaned(text=text, unsupported=tuple(bad))


def _full_year(digits: str) -> int:
    return int(digits) if len(digits) == 4 else 2000 + int(digits)


def _date_ok(day: int, month: str, year: int, periods: Periods) -> bool:
    try:
        return date(year, _MONTHS[month.lower()], day) in periods.dates
    except ValueError:
        return False


def _quantised(value: Decimal, precision: int | None) -> Decimal | None:
    if precision is None or precision < 0:
        return None
    return value.quantize(Decimal(1).scaleb(-precision), rounding=ROUND_HALF_UP)


def _candidate_values(fact: Fact, token: NumToken) -> list[Decimal]:
    """Values the fact may legitimately be written as for this token."""
    if token.is_percent:
        return [fact.value * 100] if fact.is_ratio else [fact.value]
    if token.scale is not None:
        return [fact.value]  # a scale word was written, so compare in canonical units
    return [fact.value, fact.value / fact.display_scale]


def _token_supported(token: NumToken, attached: Sequence[Fact]) -> bool:
    written = token.canonical if token.scale is not None else token.value
    for fact in attached:
        for candidate in _candidate_values(fact, token):
            if written == candidate:
                return True
            rounded = _quantised(candidate, fact.precision)
            if rounded is not None and written == rounded:
                return True
    return False


def _word_supported(value: Decimal, attached: Sequence[Fact]) -> bool:
    return any(value in (fact.value, fact.value / fact.display_scale) for fact in attached)
