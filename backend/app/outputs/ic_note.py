"""A clean, memo-style IC note built from accepted facts and code calculations.

Every figure comes from an accepted fact or from the calculation engine; the note only formats
it (rupee crore, Indian digit grouping, period labels). Optional AI wording is passed in already
checked and is shown under a heading that says it is an AI draft. Recommendation fields are
left blank for a person: the system never makes the investment decision.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Protocol

CRORE = Decimal(10_000_000)
DASH = "—"
NOT_DISCLOSED = "Not disclosed in the offer document"
RUPEE = "₹"
AI_DRAFT_LABEL = "AI draft for the reviewer to check. Figures in it come from the facts above."
# Rows whose figures the note calculates from accepted facts (shown with a "calculated" caption).
CALCULATED_ROWS = (
    "Offer size (upper band)",
    "Minimum bid",
    "Market capitalisation",
    "P/E on",
    "Price to book",
    "EBITDA margin",
    "PAT margin",
)
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


class FactRecord(Protocol):
    """Read-only view of an accepted fact; frozen records satisfy it."""

    @property
    def field_key(self) -> str: ...
    @property
    def period_key(self) -> str: ...
    @property
    def value_decimal(self) -> Decimal | None: ...
    @property
    def value_text(self) -> str | None: ...
    @property
    def unit_canonical(self) -> str: ...
    @property
    def file_name(self) -> str: ...
    @property
    def pdf_page_index(self) -> int: ...
    @property
    def printed_page_label(self) -> str: ...
    @property
    def state(self) -> str: ...


@dataclass(frozen=True)
class Block:
    """One part of a section: a paragraph, a bullet list, a two-column list or a table."""

    kind: str  # "para" | "bullets" | "kv" | "table"
    text: str = ""
    items: tuple[str, ...] = ()
    header: tuple[str, ...] = ()
    rows: tuple[tuple[str, ...], ...] = ()
    caption: str = ""


@dataclass(frozen=True)
class IcSection:
    title: str
    blocks: tuple[Block, ...]
    ai_draft: bool = False


@dataclass(frozen=True)
class IcNote:
    title: str
    memo: tuple[tuple[str, str], ...]
    banner: str
    sections: tuple[IcSection, ...]
    sources: tuple[tuple[str, str, str], ...]
    state_hash: str = ""


@dataclass(frozen=True)
class AiDraft:
    """AI wording already checked by ic_note_ai: no new numbers, no recommendation words."""

    overview: str = ""
    strengths: tuple[str, ...] = ()
    strategies: tuple[str, ...] = ()
    risks: tuple[str, ...] = ()
    model: str = ""


@dataclass(frozen=True)
class PolicyInputs:
    # Rule rows are (check, result) or (check, result, basis).
    guidelines: Sequence[tuple[str, ...]] = ()
    limits: Sequence[tuple[str, ...]] = ()
    regulatory: Sequence[tuple[str, ...]] = ()
    proposal: Sequence[tuple[str, str]] = ()
    exposure: Sequence[tuple[str, str]] = ()
    summary: str = ""


# ---------------------------------------------------------------- formatting


def _q(value: Decimal, places: int) -> Decimal:
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def indian(value: Decimal, places: int = 0) -> str:
    """Indian digit grouping: 5,72,82,100 and 4,009.75."""
    text = f"{abs(_q(value, places)):.{places}f}"
    whole, _, frac = text.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups: list[str] = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join([*groups, tail])
    sign = "-" if value < 0 and _q(value, places) != 0 else ""
    return f"{sign}{whole}{'.' + frac if frac else ''}"


def crore(rupees: Decimal | None) -> str:
    return DASH if rupees is None else indian(rupees / CRORE, 2)


def rupees_crore(rupees: Decimal | None) -> str:
    return DASH if rupees is None else f"{RUPEE}{crore(rupees)} crore"


def rupee(value: Decimal | None, places: int = 2) -> str:
    if value is None:
        return DASH
    shown = indian(value, 0) if value == value.to_integral_value() else indian(value, places)
    return f"{RUPEE}{shown}"


def times(value: Decimal | None) -> str:
    return DASH if value is None else f"{indian(value, 2)}x"


def percent(value: Decimal | None) -> str:
    return DASH if value is None else f"{indian(value, 2)}%"


def long_date(raw: str | None) -> str:
    try:
        day = date.fromisoformat(str(raw or "")[:10])
    except ValueError:
        return str(raw or DASH)
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def period_label(period_key: str) -> str:
    kind, _, end = period_key.partition(":")
    try:
        day = date.fromisoformat(end[:10])
    except ValueError:
        return period_key
    fiscal = day.year if day.month <= 3 else day.year + 1
    if kind == "FULL_YEAR":
        return f"FY{fiscal % 100:02d}"
    if kind == "STUB":
        months = (day.month - 3) % 12 or 12
        return f"{months}M FY{fiscal % 100:02d}"
    return f"{_MONTHS[day.month - 1]}-{day.year % 100:02d}"


def ratio(top: Decimal | None, bottom: Decimal | None, scale: int = 1) -> Decimal | None:
    if top is None or bottom is None or bottom == 0:
        return None
    return top / bottom * scale


# ---------------------------------------------------------------- facts index


class Facts:
    def __init__(self, records: Sequence[FactRecord]) -> None:
        self.static: dict[str, FactRecord] = {}
        self.periodic: dict[tuple[str, str], FactRecord] = {}
        self._cited: dict[str, dict[str, set[int]]] = {}
        for rec in records:
            if rec.state != "ACCEPTED" or "[" in rec.field_key:
                continue
            if rec.period_key in {"", "STATIC"}:
                self.static[rec.field_key] = rec
            else:
                self.periodic[(rec.field_key, rec.period_key)] = rec

    def _cite(self, label: str, rec: FactRecord) -> None:
        base = label.replace(" (₹)", "")
        self._cited.setdefault(base, {}).setdefault(rec.file_name, set()).add(rec.pdf_page_index)

    def sources(self) -> tuple[tuple[str, str, str], ...]:
        """One row per item: the document and the PDF pages it was read from."""
        rows = []
        for label in sorted(self._cited):
            files = self._cited[label]
            rows.append(
                (
                    label,
                    "; ".join(sorted(files)),
                    "; ".join(", ".join(str(p) for p in sorted(files[f])) for f in sorted(files)),
                )
            )
        return tuple(rows)

    def num(self, key: str, label: str = "") -> Decimal | None:
        rec = self.static.get(key)
        if rec is None or rec.value_decimal is None:
            return None
        self._cite(label or key, rec)
        return rec.value_decimal

    def text(self, key: str, label: str = "") -> str | None:
        rec = self.static.get(key)
        if rec is None:
            return None
        raw = rec.value_text if rec.value_text else rec.value_decimal
        if raw is None or not str(raw).strip():
            return None
        self._cite(label or key, rec)
        text = str(raw).strip()
        return NOT_DISCLOSED if "●" in text and len(text) <= 12 else text

    def undisclosed(self, *keys: str) -> bool:
        """True when the document prints a blank '[●]' for any of these fields."""
        for key in keys:
            rec = self.static.get(key)
            if rec is not None and rec.value_decimal is None and "●" in (rec.value_text or ""):
                self._cite(key, rec)
                return True
        return False

    def at(self, key: str, period_key: str, label: str) -> Decimal | None:
        rec = self.periodic.get((key, period_key))
        if rec is None or rec.value_decimal is None:
            return None
        self._cite(label, rec)
        return rec.value_decimal

    def periods(self) -> list[str]:
        """Financial periods, latest first: full years and the latest stub."""
        found = {
            pk
            for (key, pk) in self.periodic
            if key in {"fin.revenue_from_operations", "fin.pat"}
            and pk.split(":")[0] in {"FULL_YEAR", "STUB"}
        }
        return sorted(found, key=lambda pk: (pk.split(":", 1)[1], pk), reverse=True)[:4]


# ---------------------------------------------------------------- sections


def numbers_in_note(note: IcNote) -> frozenset[str]:
    """Every number shown outside AI sections: the AI checker allows only these."""
    found: set[str] = set()
    pattern = re.compile(r"\d[\d,]*(?:\.\d+)?")
    for section in note.sections:
        if section.ai_draft:
            continue
        for block in section.blocks:
            texts = [block.text, *block.items, *(c for row in block.rows for c in row)]
            for text in texts:
                found.update(m.replace(",", "") for m in pattern.findall(text))
    return frozenset(found)


__all__ = [
    "AI_DRAFT_LABEL",
    "AiDraft",
    "Block",
    "IcNote",
    "IcSection",
    "PolicyInputs",
    "crore",
    "indian",
    "numbers_in_note",
    "period_label",
    "rupees_crore",
]
