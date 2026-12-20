"""Number and scale parsing shared by the citation verifier and the numeric guard.

Decimal only. Indian grouping (1,23,456.78), bracket negatives (123) and scale words
(crore, lakh, million) are understood. No float anywhere.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

SCALES: dict[str, Decimal] = {
    "crore": Decimal(10_000_000),
    "crores": Decimal(10_000_000),
    "cr": Decimal(10_000_000),
    "lakh": Decimal(100_000),
    "lakhs": Decimal(100_000),
    "lac": Decimal(100_000),
    "lacs": Decimal(100_000),
    "million": Decimal(1_000_000),
    "millions": Decimal(1_000_000),
    "mn": Decimal(1_000_000),
    "billion": Decimal(1_000_000_000),
    "bn": Decimal(1_000_000_000),
    "thousand": Decimal(1_000),
}
_SCALE_WORD = r"(?:crores?|cr|lakhs?|lacs?|millions?|mn|billion|bn|thousand)"
_SCALE_RE = re.compile(rf"\b({_SCALE_WORD})\b\.?", re.IGNORECASE)
_NUMBER_RE = re.compile(
    rf"(?<![\w.])(?P<open>\()?(?P<sign>[-−–])?(?P<digits>\d[\d,]*(?:\.\d+)?)"
    rf"(?P<close>\))?(?P<tail>\s*(?:%|per\s*cent\b|{_SCALE_WORD}\b))?",
    re.IGNORECASE,
)
MAX_DIGITS = 40


@dataclass(frozen=True)
class NumToken:
    value: Decimal  # as printed, sign applied, scale NOT applied
    scale: Decimal | None  # scale word attached directly after the number
    is_percent: bool
    raw: str
    start: int
    end: int

    @property
    def canonical(self) -> Decimal:
        return self.value * (self.scale or Decimal(1))


def parse_decimal(digits: str) -> Decimal | None:
    cleaned = digits.replace(",", "")
    if not cleaned or len(cleaned) > MAX_DIGITS:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def find_numbers(text: str) -> list[NumToken]:
    """All numeric tokens in order of appearance."""
    found: list[NumToken] = []
    for match in _NUMBER_RE.finditer(text):
        value = parse_decimal(match.group("digits"))
        if value is None:
            continue
        negative = bool(match.group("sign")) or (
            bool(match.group("open")) and bool(match.group("close"))
        )
        tail = (match.group("tail") or "").strip().lower()
        scale = SCALES.get(tail) if tail and not tail.startswith(("%", "per")) else None
        found.append(
            NumToken(
                value=-value if negative else value,
                scale=scale,
                is_percent=tail.startswith(("%", "per")),
                raw=match.group(0).strip(),
                start=match.start(),
                end=match.end(),
            )
        )
    return found


def scale_in(text: str) -> Decimal | None:
    """First scale word anywhere in `text` (for example a unit label '₹ in crore')."""
    match = _SCALE_RE.search(text)
    return SCALES.get(match.group(1).lower()) if match else None
