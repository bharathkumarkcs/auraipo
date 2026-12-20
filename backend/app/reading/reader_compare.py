"""Reader A against Reader B (Annex D.9 agreement). Pure; Decimal equality, no tolerance."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum

from app.reading.numbers import parse_number
from app.reading.types import Row


class Agreement(StrEnum):
    AGREED = "AGREED"
    DISAGREE = "DISAGREE"
    SINGLE_READER = "SINGLE_READER"


@dataclass(frozen=True)
class RowB:
    """A row as Reader B gives it: a label and the raw cell texts."""

    label: str
    cells: tuple[str, ...]


@dataclass(frozen=True)
class CellComparison:
    label: str
    a: tuple[str, ...]
    b: tuple[str, ...]
    agreement: list[Agreement]
    extra_leading_b: tuple[str, ...] = ()  # e.g. a Note column Reader A reports separately


@dataclass
class Comparison:
    cells: list[CellComparison] = field(default_factory=list)
    only_a: list[str] = field(default_factory=list)
    only_b: list[str] = field(default_factory=list)

    def _count(self, kind: Agreement) -> int:
        return sum(1 for c in self.cells for x in c.agreement if x is kind)

    @property
    def agreed(self) -> int:
        return self._count(Agreement.AGREED)

    @property
    def disagree(self) -> int:
        return self._count(Agreement.DISAGREE)


def _key(label: str) -> str:
    return " ".join("".join(ch if ch.isalnum() else " " for ch in label.lower()).split())


def _cell_value(text: str) -> tuple[Decimal | None, bool]:
    """(value, is_nil) of a printed cell; (None, False) when unparseable."""
    parsed = parse_number(text)
    if parsed is None:
        return None, False
    return parsed.value, parsed.is_dash_or_nil


def _agree(a: str, b: str) -> Agreement:
    (va, nil_a), (vb, nil_b) = _cell_value(a), _cell_value(b)
    if nil_a or nil_b:
        return Agreement.AGREED if nil_a and nil_b else Agreement.DISAGREE
    if va is None or vb is None:
        return Agreement.DISAGREE
    return Agreement.AGREED if va == vb else Agreement.DISAGREE


def compare_rows(rows_a: Sequence[Row], rows_b: Sequence[RowB]) -> Comparison:
    result = Comparison()
    index_b = {_key(r.label): r for r in rows_b}
    seen: set[str] = set()
    for row in rows_a:
        key = _key(row.label)
        other = index_b.get(key)
        if other is None:
            result.only_a.append(row.label)
            continue
        seen.add(key)
        extra = max(0, len(other.cells) - len(row.raw))
        cells_b = other.cells[extra:]  # extra leading cells (a Note column) are set aside
        verdicts = [_agree(x, y) for x, y in zip(row.raw, cells_b, strict=False)]
        verdicts += [Agreement.SINGLE_READER] * abs(len(row.raw) - len(cells_b))
        result.cells.append(
            CellComparison(row.label, row.raw, cells_b, verdicts, other.cells[:extra])
        )
    result.only_b = [r.label for k, r in index_b.items() if k not in seen]
    return result
