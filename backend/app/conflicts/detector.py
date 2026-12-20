"""Pure conflict detection and non-binding source ladder (Annex D.10)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal, localcontext
from itertools import combinations

SCALE = {
    "INR": Decimal(1),
    "THOUSAND": Decimal(1000),
    "LAKH": Decimal(100000),
    "MILLION": Decimal(1000000),
    "CRORE": Decimal(10000000),
}
UNIT_RATIOS = tuple(sorted({high / low for low, high in combinations(sorted(SCALE.values()), 2)}))
PER_SHARE = "INR_PER_SHARE"
# Units compared as printed: no rupee scaling applies to a price, a count or a ratio.
PLAIN_UNITS = frozenset({PER_SHARE, "SHARES", "TIMES", "PERCENT"})
CAUSES = {"UNIT_MISMATCH", "BASIS_MISMATCH", "DISCOUNT", "ROUNDING", "SHARE_CLASS"}


def scale_to_rupees(value: Decimal, unit: str) -> Decimal:
    scale = SCALE[unit]
    with localcontext() as ctx:
        ctx.prec = max(ctx.prec, len(value.as_tuple().digits) + len(scale.as_tuple().digits))
        return value * scale


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    field_key: str
    document_id: str
    authority_tier: int
    value: Decimal | None
    unit: str = "INR"
    basis: str = "RESTATED"
    scope: str = "CONSOLIDATED"
    period: str = "FY2026"
    definition: str | None = None
    pdf_page_index: int | None = None
    table_id: str | None = None

    def __post_init__(self) -> None:
        if self.authority_tier not in range(1, 7) or (
            self.unit not in SCALE and self.unit not in PLAIN_UNITS
        ):
            raise ValueError("Invalid source tier or unit")
        if self.value is not None and (
            not isinstance(self.value, Decimal) or not self.value.is_finite()
        ):
            raise TypeError("Candidate value must be finite Decimal")

    @property
    def canonical_value(self) -> Decimal | None:
        if self.value is None or self.unit in PLAIN_UNITS:
            return self.value
        return scale_to_rupees(self.value, self.unit)


@dataclass(frozen=True)
class Conflict:
    field_key: str
    kind: str
    candidates: tuple[Candidate, ...]
    suggested_candidate_id: str | None
    material: bool
    causes: tuple[str, ...]
    status: str = "OPEN"


@dataclass(frozen=True)
class ConflictDecision:
    conflict: Conflict
    selected_candidate_id: str
    reason: str
    reviewer_id: str

    def __post_init__(self) -> None:
        if len(self.reason.strip()) < 10:
            raise ValueError("Decision reason must be at least 10 characters")
        if self.selected_candidate_id not in {
            item.candidate_id for item in self.conflict.candidates
        }:
            raise ValueError("Selected candidate is not in conflict")
        if not self.reviewer_id.strip():
            raise ValueError("Reviewer required")


def _distinct_sources(candidates: Sequence[Candidate]) -> bool:
    return any(
        left.document_id != right.document_id
        or (
            None not in (left.pdf_page_index, right.pdf_page_index)
            and left.pdf_page_index != right.pdf_page_index
        )
        or (None not in (left.table_id, right.table_id) and left.table_id != right.table_id)
        for left, right in combinations(candidates, 2)
    )


def detect_conflict(
    candidates: Sequence[Candidate],
    *,
    critical: bool = True,
    known_adjustments: Mapping[str, Decimal] | None = None,
) -> Conflict | None:
    """Return an open conflict, with a rank suggestion only; never choose a value."""
    if not _distinct_sources(candidates):
        return None
    if known_adjustments and not set(known_adjustments).issubset(CAUSES):
        raise ValueError("Unknown conflict cause")
    if len({item.field_key for item in candidates}) != 1:
        raise ValueError("Candidates must have the same field key")
    items = tuple(candidates)
    values = [item.canonical_value for item in items]
    mixed_dimensions = len({item.unit == PER_SHARE for item in items}) > 1
    if all(value is None for value in values):
        return None
    if any(value is None for value in values):
        kind = "MISSING_IN_SOURCE"
        causes: tuple[str, ...] = ()
    elif len({item.period for item in items}) > 1:
        kind, causes = "PERIOD", ()
    elif mixed_dimensions:
        kind, causes = "UNIT", ("UNIT_MISMATCH",)
    elif (
        len(set(values)) == 1
        and len({item.basis for item in items}) == 1
        and len({item.scope for item in items}) == 1
    ):
        return None
    else:
        numeric = [value for value in values if value is not None]
        low, high = min(numeric), max(numeric)
        magnitudes = [abs(value) for value in numeric]
        smallest, largest = min(magnitudes), max(magnitudes)
        ratio = largest / smallest if smallest > 0 else Decimal(0)
        if any(abs(ratio / target - 1) <= Decimal("0.01") for target in UNIT_RATIOS):
            kind, causes = "UNIT", ("UNIT_MISMATCH",)
        elif len({item.basis for item in items}) > 1 or len({item.scope for item in items}) > 1:
            kind, causes = "BASIS", ("BASIS_MISMATCH",)
        else:
            difference = high - low
            known = known_adjustments or {}
            matches = tuple(name for name, amount in known.items() if amount == difference)
            if matches:
                kind, causes = "DEFINITION", matches
            else:
                kind, causes = "VALUE", ()
    if kind in {"UNIT", "BASIS", "PERIOD", "MISSING_IN_SOURCE", "DEFINITION"} or critical:
        material = True
    else:
        numeric = [value for value in values if value is not None]
        high, low = max(numeric), min(numeric)
        material = low == 0 or (high - low) / abs(low) >= Decimal("0.005")
    suggested = min(items, key=lambda item: (item.authority_tier, item.candidate_id)).candidate_id
    return Conflict(items[0].field_key, kind, items, suggested, material, causes)
