"""Arithmetic checks across the offer's printed terms (Decimal only, no AI).

A check runs only when every term was read once with a value. A missing term gives no result, and
a nil is never read as zero. The tolerance is one unit in the last printed decimal place of the
coarsest figure, because each printed figure is rounded separately. A failure is filed as a
conflict for a person; the system never picks a side.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal

from app.extract.candidate_store import ConflictItem, conflict_items_from_footing
from app.extract.footing import FootingResult, FootingStatus
from app.models.fields import FieldCandidate
from app.reading.pipeline import ExtractedCandidate

FRESH_PLUS_OFS = "fresh issue + offer for sale = total size"
PRE_PLUS_FRESH = "pre-issue + fresh shares = post-issue shares"
PRICE_BAND_SAME = "price band {end} is the same on every page"

# (name, summed terms, total); a term lists the field names it may be read under, in order
_Term = tuple[str, ...]
_SUMS: tuple[tuple[str, tuple[_Term, ...], _Term], ...] = (
    (
        FRESH_PLUS_OFS,
        (("issue.fresh_issue_amount",), ("issue.ofs_amount",)),
        ("issue.total_size_gross",),
    ),
    (
        PRE_PLUS_FRESH,
        (("cap.pre_issue_shares", "issue.pre_offer_shares"), ("issue.fresh_shares",)),
        ("cap.post_issue_shares", "issue.post_offer_shares"),
    ),
)
_BAND_ENDS = (("floor", "issue.price_band_floor"), ("cap", "issue.price_band_cap"))


def _decimals(value: Decimal) -> int:
    exponent = value.as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def _usable(
    candidates: Sequence[ExtractedCandidate],
) -> dict[str, list[ExtractedCandidate]]:
    found: dict[str, list[ExtractedCandidate]] = defaultdict(list)
    for cand in candidates:
        if cand.status == "FOUND" and cand.value_decimal is not None:
            found[cand.field_key].append(cand)
    return found


def _scaled(cand: ExtractedCandidate) -> Decimal:
    assert cand.value_decimal is not None
    return cand.value_decimal * (cand.unit_scale or 1)


def _single(items: list[ExtractedCandidate]) -> ExtractedCandidate | None:
    """The one reading of a term: repeats of the same value are fine, a clash is not."""
    values = {_scaled(c) for c in items}
    return min(items, key=lambda c: c.page_index0) if len(values) == 1 else None


def _term(
    names: _Term, found: dict[str, list[ExtractedCandidate]]
) -> tuple[str, ExtractedCandidate] | None:
    """The first name that was read, with its one reading; None when absent or in clash."""
    for name in names:
        if name in found:
            single = _single(found[name])
            return None if single is None else (name, single)
    return None


def _sum_check(
    name: str,
    terms: tuple[_Term, ...],
    total: _Term,
    found: dict[str, list[ExtractedCandidate]],
) -> FootingResult | None:
    picked = [_term(names, found) for names in (*terms, total)]
    if any(p is None for p in picked):
        return None
    chosen = [p for p in picked if p is not None]
    parts, whole = [c for _, c in chosen[:-1]], chosen[-1][1]
    left = sum((_scaled(p) for p in parts), Decimal(0))
    right = _scaled(whole)
    tolerance = max(  # the coarsest printed figure sets the rounding unit
        Decimal(1).scaleb(-_decimals(c.value_decimal or Decimal(0))) * (c.unit_scale or 1)
        for _, c in chosen
    )
    difference = abs(left - right)
    pages = tuple(sorted({c.page_index0 + 1 for _, c in chosen}))
    return FootingResult(
        identity=name, page_index=pages[0], period_end=None, scope=None, pages=pages,
        status=FootingStatus.PASS if difference <= tolerance else FootingStatus.FAIL,
        left=left, right=right, difference=difference,
        inputs={key: _scaled(c) for key, c in chosen},
    )  # fmt: skip


def _band_check(
    end: str, key: str, found: dict[str, list[ExtractedCandidate]]
) -> FootingResult | None:
    items = found.get(key, [])
    values = {_scaled(c) for c in items}
    if len(items) < 2:
        return None
    pages = tuple(sorted({c.page_index0 + 1 for c in items}))
    ordered = sorted(values)
    clash = len(values) > 1
    return FootingResult(
        identity=PRICE_BAND_SAME.format(end=end), page_index=pages[0], period_end=None, scope=None,
        pages=pages, status=FootingStatus.FAIL if clash else FootingStatus.PASS,
        left=ordered[0], right=ordered[-1], difference=ordered[-1] - ordered[0],
        inputs={key: ordered[-1]},
    )  # fmt: skip


def check_offer_terms(candidates: Sequence[ExtractedCandidate]) -> list[FootingResult]:
    """Results for the offer-term checks whose terms were all read; others give nothing."""
    found = _usable(candidates)
    results = [_sum_check(name, terms, total, found) for name, terms, total in _SUMS]
    results += [_band_check(end, key, found) for end, key in _BAND_ENDS]
    return [r for r in results if r is not None]


def offer_conflict_items(
    candidates: Sequence[ExtractedCandidate], rows: Sequence[FieldCandidate]
) -> list[ConflictItem]:
    """One conflict item per failed offer check; the stored rows name the candidates involved."""
    return conflict_items_from_footing(check_offer_terms(candidates), rows)
