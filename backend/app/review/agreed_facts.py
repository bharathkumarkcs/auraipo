"""Which facts "Accept all agreed facts" may accept for a person, and which it leaves alone.

A fact (one field in one period) is agreed when every reading of it prints the same value, at
least one reading comes from a document's text layer (not a scan and not an AI suggestion), it
has no open conflict and nobody has decided it yet. Everything else stays for a person to look
at, with the reason counted. Nothing here writes; the route records each acceptance as the
person's own, with an audit event, exactly as a single Accept does.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from app.conflicts.detector import SCALE
from app.models.fields import FieldCandidate

TEXT_READERS = frozenset({"A", "RULE"})  # read from a document's text layer
REASON = "Accepted with 'Accept all agreed facts': every reading prints the same value"

Key = tuple[str, str]  # field_key, period_key


@dataclass
class AgreedSelection:
    picks: list[FieldCandidate] = field(default_factory=list)
    left: dict[str, int] = field(default_factory=lambda: defaultdict(int))


def _value(row: FieldCandidate) -> object:
    if row.value_decimal is not None:
        return row.value_decimal.normalize()
    return (row.value_text or "").strip()


def _rupees(row: FieldCandidate) -> Decimal | None:
    if row.value_decimal is None or row.unit_canonical not in SCALE:
        return None
    return row.value_decimal * SCALE[row.unit_canonical]


def rupees_of(row: FieldCandidate) -> Decimal | None:
    """The reading as a rupee amount, when it is a money value with a known scale."""
    return _rupees(row)


def _agree(rows: Sequence[FieldCandidate]) -> bool:
    """Same printed value everywhere, or the same rupee amount when every row has a unit."""
    if len({_value(r) for r in rows}) == 1:
        return True
    rupees = [_rupees(r) for r in rows]
    return None not in rupees and len(set(rupees)) == 1


def _best(rows: Sequence[FieldCandidate]) -> FieldCandidate:
    """The reading to accept: a text-layer reading, with its unit and scope, earliest page."""
    return min(
        (r for r in rows if r.reader in TEXT_READERS),
        key=lambda r: (r.unit_canonical is None, r.scope is None, r.pdf_page_index or 0, r.id),
    )


def select_agreed(
    rows: Iterable[FieldCandidate], *, blocked: set[Key], decided: set[Key]
) -> AgreedSelection:
    """Split the deal's pending readings into facts to accept and facts left for a person.

    `blocked`: field and period pairs with an open conflict. `decided`: pairs a person has
    already accepted, corrected or marked not available.
    """
    groups: dict[Key, list[FieldCandidate]] = defaultdict(list)
    for row in rows:
        if row.validation_status == "PENDING" and (row.value_decimal is not None or row.value_text):
            groups[(row.field_key, row.period_key)].append(row)
    out = AgreedSelection()
    for key in sorted(groups):
        members = groups[key]
        if key in decided:
            out.left["already decided"] += 1
        elif key in blocked:
            out.left["open conflict"] += 1
        elif not _agree(members):
            out.left["readings disagree"] += 1
        elif not any(r.reader in TEXT_READERS for r in members):
            out.left["only from a scan or an AI suggestion"] += 1
        else:
            out.picks.append(_best(members))
    return out


def disagreeing(rows: Iterable[FieldCandidate], *, decided: set[Key]) -> list[Key]:
    """Field and period pairs whose pending readings print different values, still undecided."""
    groups: dict[Key, list[FieldCandidate]] = defaultdict(list)
    for row in rows:
        if row.validation_status == "PENDING" and (row.value_decimal is not None or row.value_text):
            groups[(row.field_key, row.period_key)].append(row)
    return [key for key in sorted(groups) if key not in decided and not _agree(groups[key])]
