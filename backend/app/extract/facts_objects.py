"""The utilisation table of the objects section: the items and their total (no AI).

The table is found by its printed header (a `Particulars` line with an amount column and a
percentage column) and read to the `Total` row. Items are the labels of the rows that end in an
amount and a percentage; a label may wrap over several lines. A blank amount ([●]) is reported as
not disclosed, never filled in.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal

from app.extract.facts_common import BLANK, FOUND, NOT_DISCLOSED, Fact, one_line

OBJECTS_KEYS = ("obj.items", "obj.total_fresh_utilisation")

_AMOUNT = rf"(?:{re.escape(BLANK)}|\d[\d,]*(?:\.\d+)?)"
_HEADER = re.compile(r"Particulars[^\n]*(?:Amount|Estimated)[^\n]*(?:Percentage|%)[^\n]*\n", re.I)
_ROW_TAIL = re.compile(rf"\s+(?:\(?\d\)?\s+)?{_AMOUNT}(?:\s+{_AMOUNT}\s*%?|\s*%)\s*$")
_TOTAL = re.compile(rf"^Total\s*(?:\(\d\))?\s+({_AMOUNT})(?:\s+[\d.]+\s*%?)?\s*$", re.I)
_MAX_LINES = 40
_SCALE = re.compile(r"\b(million|crore|lakh)s?\b", re.I)


def _unit(header: str) -> str:
    scale = _SCALE.search(header)
    return f"INR {scale.group(1).lower()}" if scale else ""


def _table_lines(header: re.Match[str], text: str) -> list[str] | None:
    lines = [ln.strip() for ln in text[header.end() :].splitlines()][:_MAX_LINES]
    for index, line in enumerate(lines):
        if _TOTAL.match(line):
            return lines[: index + 1]
    return None


def _items(lines: Sequence[str]) -> list[str]:
    items: list[str] = []
    label = ""
    for line in lines[:-1]:
        label = f"{label} {line}".strip()
        stripped = _ROW_TAIL.sub("", label)
        if stripped != label:
            items.append(one_line(re.sub(r"\(\d\)", "", stripped)).strip())
            label = ""
    return [item for item in items if item]


def extract_objects_facts(pages: Sequence[str]) -> list[Fact]:
    for index, text in enumerate(pages):
        header = _HEADER.search(text)
        lines = _table_lines(header, text) if header else None
        if header is None or lines is None:
            continue
        items = _items(lines)
        total = _TOTAL.match(lines[-1])
        if not items or total is None:
            continue
        out = [
            Fact(
                "obj.items",
                "; ".join(items),
                index,
                one_line(" ".join(lines))[:160],
                FOUND,
            )
        ]
        amount = total.group(1)
        out.append(
            Fact(
                "obj.total_fresh_utilisation",
                None if amount == BLANK else str(Decimal(amount.replace(",", ""))),
                index,
                one_line(lines[-1]),
                NOT_DISCLOSED if amount == BLANK else FOUND,
                unit="" if amount == BLANK else _unit(header.group(0)),
            )
        )
        return out
    return []
