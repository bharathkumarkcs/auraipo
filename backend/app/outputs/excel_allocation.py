"""Allocation by category and application scenarios, written into the working's own sheet.

Category shares come only from accepted facts; a category that was not read says so. Amounts are
in crore (shares x price at the floor and at the cap). Scenarios follow the working's own method:
the expected allotment is the amount applied divided by the subscription multiple (FM-70). The
multiples are scenario inputs, not facts, and are labelled so.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal

from openpyxl import Workbook

from app.calc.engine import Fact, evaluate

CRORE = Decimal("10000000")
TWO_DP = Decimal("0.01")
SCENARIO_MULTIPLES = (Decimal(10), Decimal(20), Decimal(40), Decimal(50), Decimal(60))
NOT_AVAILABLE = "Not available"
CATEGORIES = (
    ("QIB", "issue.qib_shares"),
    ("Non-institutional", "issue.nii_shares"),
    ("Retail", "issue.retail_shares"),
    ("Anchor portion", "issue.anchor_portion_shares"),
)
AMOUNT_FORMAT = "#,##0.00"


def _crore(rupees: Decimal) -> Decimal:
    return (rupees / CRORE).quantize(TWO_DP, ROUND_HALF_UP)


def _allotment(applied: Decimal, multiple: Decimal) -> Decimal | None:
    facts = {
        "application_shares": Fact(applied, "scenario", period_kind="STATIC"),
        "oversubscription_multiple": Fact(multiple, "scenario", period_kind="STATIC"),
    }
    result = evaluate("FM-70", facts)
    return result.value if isinstance(result.value, Decimal) else None


def _derived_shares(facts: Mapping[str, Decimal]) -> dict[str, Decimal]:
    """Category shares from the net offer and each category's accepted share, when not stated."""
    offered = facts.get("issue.ofs_shares", Decimal(0)) + facts.get(
        "issue.fresh_shares", Decimal(0)
    )
    net = offered - facts.get("issue.employee_reservation_shares", Decimal(0))
    out: dict[str, Decimal] = {}
    if net > 0:
        for key, pct_key in (("issue.qib_shares", "issue.qib_pct"),
                             ("issue.nii_shares", "issue.nii_pct"),
                             ("issue.retail_shares", "issue.retail_pct")):  # fmt: skip
            if pct_key in facts:
                out[key] = (net * facts[pct_key] / 100).to_integral_value(ROUND_FLOOR)
    if "anchor.total_shares" in facts:
        out["issue.anchor_portion_shares"] = facts["anchor.total_shares"]
    return out


def fill_allocation_sheet(
    book: Workbook, facts: Mapping[str, Decimal], *, proposal_amount: Decimal | None
) -> None:
    sheet = book.create_sheet("Allocation")
    floor = facts.get("issue.price_floor", facts.get("issue.price_band_floor"))
    cap = facts.get("issue.price_cap", facts.get("issue.price_band_cap"))
    sheet.append(
        (
            "Category",
            "Shares",
            "Amount at floor price (crore)",
            "Amount at cap price (crore)",
        )
    )
    derived = _derived_shares(facts)
    for label, key in CATEGORIES:
        shares = facts.get(key, derived.get(key))
        if shares is None:
            sheet.append((label, NOT_AVAILABLE, NOT_AVAILABLE, NOT_AVAILABLE))
            continue
        sheet.append(
            (
                label,
                shares,
                _crore(shares * floor) if floor is not None else NOT_AVAILABLE,
                _crore(shares * cap) if cap is not None else NOT_AVAILABLE,
            )
        )
        for col in (3, 4):
            sheet.cell(sheet.max_row, col).number_format = AMOUNT_FORMAT
    if proposal_amount is None:
        return
    sheet.append(())
    sheet.append(("Application scenarios (scenario inputs, not facts)",))
    sheet.append(("Subscription multiple", "Expected allotment (crore)"))
    for multiple in SCENARIO_MULTIPLES:
        allotted = _allotment(proposal_amount, multiple)
        if allotted is not None:
            sheet.append((multiple, _crore(allotted)))
            sheet.cell(sheet.max_row, 2).number_format = AMOUNT_FORMAT
