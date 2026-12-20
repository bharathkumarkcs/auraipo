"""SYNTHETIC anchor list until the official Tonbo anchor file is available."""

from datetime import date
from decimal import Decimal

import pytest
from app.calc.anchor import (
    AnchorAllocation,
    AnchorBook,
    analyse_anchor_book,
    lock_in_calendar,
)


def book() -> AnchorBook:
    return AnchorBook(
        allocations=(
            AnchorAllocation("SYNTHETIC-A", "MF", 100, Decimal("70000")),
            AnchorAllocation("SYNTHETIC-B", "FPI", 200, Decimal("140000")),
            AnchorAllocation("SYNTHETIC-C", "MF", 300, Decimal("210000")),
            AnchorAllocation("SYNTHETIC-D", "INSURANCE", 400, Decimal("280000")),
            AnchorAllocation("SYNTHETIC-E", "MF", 500, Decimal("350000")),
        ),
        allotment_date=date(2026, 10, 14),
        post_issue_shares=10000,
        num_applications=10,
        data_label="SYNTHETIC",
    )


def test_anchor_top_k_and_category_share() -> None:
    result = analyse_anchor_book(book())
    assert result.top_k_percent[1].quantize(Decimal("0.01")) == Decimal("33.33")
    assert result.top_k_percent[5] == Decimal(100)
    assert result.category_percent["MF"] == Decimal(60)
    assert result.applications_per_investor == Decimal(2)


def test_anchor_lock_in_calendar_uses_30_and_90_days() -> None:
    result = lock_in_calendar(book())
    assert [(item.release_date, item.shares_freed) for item in result] == [
        (date(2026, 11, 13), 750),
        (date(2027, 1, 12), 750),
    ]
    assert all(item.data_label == "SYNTHETIC" for item in result)
    assert result[0].supply_freed_percent == Decimal("7.5")


def test_anchor_book_rejects_unlabelled_fixture() -> None:
    with pytest.raises(ValueError, match="SYNTHETIC"):
        AnchorBook(book().allocations, date(2026, 10, 14), 10000, 10, "PUBLIC")


def test_odd_anchor_share_total_needs_review() -> None:
    odd = AnchorBook(
        (AnchorAllocation("SYNTHETIC-A", "MF", 3, Decimal(2100)),),
        date(2026, 10, 14),
        100,
        1,
        "SYNTHETIC",
    )
    with pytest.raises(ValueError, match="odd"):
        lock_in_calendar(odd)
