"""Inputs the public-regulation packs test, worked out from accepted facts with Decimal only.

Each derived value names every fact it used, and carries the weakest review state among
them, so a fact still under review cannot make a derived check look settled.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_FLOOR, Decimal

from app.policy.engine import Input

HUNDRED = Decimal(100)
_EBITDA_LINES = (
    "fin.pbt",
    "fin.finance_costs",
    "fin.depreciation_amortisation",
    "fin.other_income",
)


@dataclass(frozen=True)
class AnnualFact:
    """One accepted full-year figure (already scaled to rupees)."""

    field_key: str
    period_key: str
    value: Decimal
    evidence_id: str
    state: str


def _first(inputs: Mapping[str, Input], *keys: str) -> Input | None:
    for key in keys:
        item = inputs.get(key)
        if item is not None and item.value is not None:
            return item
    return None


def _number(item: Input | None) -> Decimal | None:
    return item.value if item is not None and isinstance(item.value, Decimal) else None


def _date(item: Input | None) -> date | None:
    if item is None or not isinstance(item.value, str):
        return None
    try:
        return date.fromisoformat(item.value.strip())
    except ValueError:
        return None


def _combine(
    value: Decimal | tuple[Decimal, Decimal, Decimal], key: str, parts: Iterable[Input]
) -> Input:
    used = list(parts)
    state = next((part.state for part in used if part.state != "ACCEPTED"), "ACCEPTED")
    evidence = "|".join(dict.fromkeys(part.evidence_id for part in used))
    return Input(value=value, evidence_id=f"derived:{key}:{evidence}", state=state)


def _price_inputs(inputs: Mapping[str, Input], out: dict[str, Input]) -> None:
    floor = _first(inputs, "issue.price_band_floor", "issue.price_floor")
    cap = _first(inputs, "issue.price_band_cap", "issue.price_cap")
    floor_value, cap_value = _number(floor), _number(cap)
    if floor is None or cap is None or floor_value is None or cap_value is None:
        return
    if floor_value <= 0 or cap_value <= 0:
        return
    key = "derived.price_band_cap_pct_of_floor"
    out[key] = _combine(cap_value / floor_value * HUNDRED, key, (cap, floor))
    lot = _first(inputs, "issue.lot_size")
    lot_value = _number(lot)
    if lot is not None and lot_value is not None and lot_value > 0:
        for name, price, item in (
            ("floor", floor_value, floor),
            ("cap", cap_value, cap),
        ):
            key = f"derived.lot_value_at_{name}"
            out[key] = _combine(lot_value * price, key, (lot, item))
    discount = _first(inputs, "issue.employee_discount_per_share")
    discount_value = _number(discount)
    if discount is not None and discount_value is not None and discount_value >= 0:
        key = "derived.employee_discount_pct_of_floor"
        out[key] = _combine(discount_value / floor_value * HUNDRED, key, (discount, floor))


def _offer_inputs(inputs: Mapping[str, Input], out: dict[str, Input]) -> None:
    post = _first(inputs, "cap.post_issue_shares", "issue.post_offer_shares")
    post_value = _number(post)
    if post is None or post_value is None or post_value <= 0:
        return
    reservation = _first(inputs, "issue.employee_reservation_shares")
    reservation_value = _number(reservation)
    if reservation is not None and reservation_value is not None and reservation_value >= 0:
        key = "derived.employee_reservation_pct_of_post_issue"
        out[key] = _combine(reservation_value / post_value * HUNDRED, key, (reservation, post))
    offer_parts: list[Input] = [post]
    fresh = _first(inputs, "issue.fresh_shares")
    fresh_value = _number(fresh)
    if fresh is not None and fresh_value is not None:
        offer_parts.append(fresh)
    else:
        pre = _first(inputs, "issue.pre_offer_shares")
        pre_value = _number(pre)
        if pre is None or pre_value is None or post_value < pre_value:
            return
        fresh_value = post_value - pre_value
        offer_parts.append(pre)
    ofs = _first(inputs, "issue.ofs_shares")
    ofs_value = _number(ofs) if ofs is not None else Decimal(0)
    if ofs is not None:
        offer_parts.append(ofs)
    if fresh_value < 0 or ofs_value is None or ofs_value < 0:
        return
    offer_shares = fresh_value + ofs_value
    if offer_shares <= 0:
        return
    key = "derived.offer_pct_of_post_issue"
    out[key] = _combine(offer_shares / post_value * HUNDRED, key, offer_parts)
    for name, fact_keys in (
        ("floor", ("issue.price_band_floor", "issue.price_floor")),
        ("cap", ("issue.price_band_cap", "issue.price_cap")),
    ):
        price = _first(inputs, *fact_keys)
        price_value = _number(price)
        if price is None or price_value is None or price_value <= 0:
            continue
        key = f"derived.offer_value_at_{name}"
        out[key] = _combine(offer_shares * price_value, key, (*offer_parts, price))
        key = f"derived.post_issue_mcap_at_{name}"
        out[key] = _combine(post_value * price_value, key, (post, price))


def _anchor_inputs(inputs: Mapping[str, Input], out: dict[str, Input]) -> None:
    anchor = _first(inputs, "issue.anchor_bid_date", "issue.anchor_bidding_date")
    opening = _first(inputs, "issue.open_date", "issue.bid_open_date")
    anchor_day, open_day = _date(anchor), _date(opening)
    if anchor is None or opening is None or anchor_day is None or open_day is None:
        return
    if open_day <= anchor_day:
        return
    # Weekdays from the anchor day to the opening day: Friday to Monday is one. Exchange
    # holidays are not known here, so a holiday in between still counts.
    gap = sum(
        1
        for offset in range(1, (open_day - anchor_day).days + 1)
        if (anchor_day + timedelta(days=offset)).weekday() < 5
    )
    key = "derived.anchor_bid_weekdays_before_open"
    out[key] = _combine(Decimal(gap), key, (anchor, opening))


def _ebitda_inputs(annual: Iterable[AnnualFact], out: dict[str, Input]) -> None:
    by_period: dict[str, dict[str, AnnualFact]] = {}
    for fact in annual:
        if fact.field_key in _EBITDA_LINES and fact.period_key.startswith("FULL_YEAR:"):
            by_period.setdefault(fact.period_key, {})[fact.field_key] = fact
    complete = [
        (period, lines)
        for period, lines in sorted(by_period.items())
        if all(line in lines for line in _EBITDA_LINES)
    ]
    if len(complete) < 3:
        return
    values: list[Decimal] = []
    parts: list[Input] = []
    for _period, lines in complete[-3:]:
        pbt, finance, depreciation, other = (lines[line] for line in _EBITDA_LINES)
        values.append(pbt.value + finance.value + depreciation.value - other.value)
        parts.extend(
            Input(fact.value, fact.evidence_id, state=fact.state)
            for fact in (pbt, finance, depreciation, other)
        )
    key = "derived.ebitda_last3"
    out[key] = _combine((values[0], values[1], values[2]), key, parts)


def _allotted_holding_inputs(inputs: Mapping[str, Input], out: dict[str, Input]) -> None:
    """After allotment: the bank's allotted shares as a share of the company."""
    allotted = _first(inputs, "bank.allotted_shares")
    post = _first(inputs, "cap.post_issue_shares", "issue.post_offer_shares")
    allotted_value, post_value = _number(allotted), _number(post)
    if allotted is None or post is None or allotted_value is None or post_value is None:
        return
    if allotted_value < 0 or post_value <= 0:
        return
    key = "derived.bank.allotted_holding_pct"
    out[key] = _combine(allotted_value / post_value * HUNDRED, key, (allotted, post))


def _bank_holding_inputs(inputs: Mapping[str, Input], out: dict[str, Input]) -> None:
    """Shares the proposal buys at the cap price, in whole lots, and their share of the company."""
    proposed = _first(inputs, "bank.proposed_application_rs")
    cap = _first(inputs, "issue.price_band_cap", "issue.price_cap")
    proposed_value, cap_value = _number(proposed), _number(cap)
    if proposed is None or cap is None or proposed_value is None or cap_value is None:
        return
    if proposed_value < 0 or cap_value <= 0:
        return
    parts: list[Input] = [proposed, cap]
    shares = (proposed_value / cap_value).to_integral_value(rounding=ROUND_FLOOR)
    lot = _first(inputs, "issue.lot_size")
    lot_value = _number(lot)
    if lot is not None and lot_value is not None and lot_value > 0:
        shares = (shares / lot_value).to_integral_value(rounding=ROUND_FLOOR) * lot_value
        parts.append(lot)
    key = "derived.bank.proposed_shares"
    out[key] = _combine(shares, key, parts)
    post = _first(inputs, "cap.post_issue_shares", "issue.post_offer_shares")
    post_value = _number(post)
    if post is None or post_value is None or post_value <= 0:
        return
    key = "derived.bank.holding_pct_post_issue"
    out[key] = _combine(shares / post_value * HUNDRED, key, (*parts, post))


def derive_public_inputs(
    inputs: Mapping[str, Input], annual: Iterable[AnnualFact]
) -> dict[str, Input]:
    """Derived inputs; a value is left out when any fact it needs is missing or unusable."""
    out: dict[str, Input] = {}
    _price_inputs(inputs, out)
    _offer_inputs(inputs, out)
    _anchor_inputs(inputs, out)
    _ebitda_inputs(annual, out)
    _bank_holding_inputs(inputs, out)
    _allotted_holding_inputs(inputs, out)
    return out
