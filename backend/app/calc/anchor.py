"""Pure anchor analytics and labelled 30/90-day lock-in calendar."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.calc.engine import Fact, evaluate


@dataclass(frozen=True)
class AnchorAllocation:
    investor_id: str
    category: str
    shares: int
    amount_inr: Decimal

    def __post_init__(self) -> None:
        if not self.investor_id or not self.category or self.shares <= 0:
            raise ValueError("Anchor investor, category and positive shares required")
        if not isinstance(self.amount_inr, Decimal) or not self.amount_inr.is_finite():
            raise TypeError("Anchor amount must be finite Decimal")


@dataclass(frozen=True)
class AnchorBook:
    allocations: tuple[AnchorAllocation, ...]
    allotment_date: date
    post_issue_shares: int
    num_applications: int
    data_label: str = "SYNTHETIC"
    source_file_id: str | None = None

    def __post_init__(self) -> None:
        if not self.allocations or self.post_issue_shares <= 0 or self.num_applications < 0:
            raise ValueError("Complete anchor book required")
        if len({item.investor_id for item in self.allocations}) != len(self.allocations):
            raise ValueError("Duplicate anchor investor")
        if self.data_label != "SYNTHETIC" and not self.source_file_id:
            raise ValueError("Use SYNTHETIC until the anchor source file exists")


@dataclass(frozen=True)
class AnchorAnalysis:
    top_k_percent: dict[int, Decimal]
    category_percent: dict[str, Decimal]
    applications_per_investor: Decimal
    data_label: str


@dataclass(frozen=True)
class LockInTranche:
    release_date: date
    shares_freed: int
    supply_freed_percent: Decimal
    lock_in_days: int
    data_label: str
    verification_flag: str = "UNVERIFIED_ICDR"


def _amount_facts(book: AnchorBook) -> dict[str, Fact]:
    facts = {
        "anchor_total_amount": Fact(
            sum((item.amount_inr for item in book.allocations), Decimal(0)),
            "SYNTHETIC.anchor_total",
        )
    }
    facts.update(
        {item.investor_id: Fact(item.amount_inr, item.investor_id) for item in book.allocations}
    )
    return facts


def analyse_anchor_book(book: AnchorBook) -> AnchorAnalysis:
    facts = _amount_facts(book)
    top_k: dict[int, Decimal] = {}
    for count in (1, 5, 10):
        result = evaluate("FM-32", facts, k=count)
        if not isinstance(result.value, Decimal):
            raise ValueError(f"Anchor concentration blocked: {result.reason}")
        top_k[count] = result.value
    categories = {item.investor_id: item.category for item in book.allocations}
    by_category: dict[str, Decimal] = {}
    for category in sorted(set(categories.values())):
        result = evaluate("FM-33", facts, categories=categories, target_category=category)
        if not isinstance(result.value, Decimal):
            raise ValueError(f"Anchor category blocked: {result.reason}")
        by_category[category] = result.value
    applications = evaluate(
        "FM-37",
        {
            "num_applications": Fact(Decimal(book.num_applications), "SYNTHETIC.applications"),
            "num_investors": Fact(Decimal(len(book.allocations)), "SYNTHETIC.investors"),
        },
    )
    if not isinstance(applications.value, Decimal):
        raise ValueError(f"Applications ratio blocked: {applications.reason}")
    return AnchorAnalysis(top_k, by_category, applications.value, book.data_label)


def lock_in_calendar(book: AnchorBook) -> tuple[LockInTranche, LockInTranche]:
    """DD-16: two equal share tranches, dated 30 and 90 days after allotment."""
    total_shares = sum(item.shares for item in book.allocations)
    if total_shares % 2:
        raise ValueError("An odd anchor share total needs review before a 50/50 split")
    half = total_shares // 2
    dates = {"anchor_allotment_date": book.allotment_date}
    tranches: list[LockInTranche] = []
    for formula_id, days in (("FM-34", 30), ("FM-35", 90)):
        release = evaluate(formula_id, {}, dates=dates)
        supply = evaluate(
            "FM-36",
            {
                "shares_freed": Fact(Decimal(half), "SYNTHETIC.anchor_tranche"),
                "post_issue_shares": Fact(
                    Decimal(book.post_issue_shares), "SYNTHETIC.post_issue_shares"
                ),
            },
        )
        if not isinstance(release.value, date) or not isinstance(supply.value, Decimal):
            raise ValueError("Anchor lock-in calculation blocked")
        tranches.append(LockInTranche(release.value, half, supply.value, days, book.data_label))
    return tranches[0], tranches[1]
