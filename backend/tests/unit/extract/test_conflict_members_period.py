"""Conflicts carry their candidates when stored period keys are prefixed (FULL_YEAR:). SYNTHETIC."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.extract.candidate_store import (
    conflict_items_from_footing,
    conflict_items_from_second_reader,
)
from app.extract.footing import FootingResult, FootingStatus
from app.models.fields import FieldCandidate
from app.reading.second_reader import Disagreement

END = date(2026, 3, 31)


def _row(cid: str, key: str, page: int, scope: str | None = None) -> FieldCandidate:
    return FieldCandidate(
        id=cid, deal_id="d1", field_key=key, value_decimal=Decimal("100.00"),
        period_key="FULL_YEAR:2026-03-31", period_end=END, pdf_page_index=page,
        reader="RULE", scope=scope,
    )  # fmt: skip


def test_second_reader_conflict_lists_the_reader_a_candidate() -> None:
    # stored rows carry 1-based pages; the second reader reports a 0-based index (12 -> 13)
    rows = [
        _row("c1", "fin.revenue_from_operations", 13),
        _row("c2", "fin.pat", 13),
        _row("c3", "fin.revenue_from_operations", 12),
    ]
    disagreement = Disagreement(
        "fin.revenue_from_operations", END, 12, Decimal("100.00"), Decimal("90.00")
    )
    items = conflict_items_from_second_reader([disagreement], rows)
    assert items[0].candidate_ids == ("c1",)


def test_footing_conflict_lists_its_candidates_with_prefixed_period_keys() -> None:
    rows = [
        _row("a", "bs.total_assets", 5, "restated_consolidated"),
        _row("b", "bs.total_equity", 5, "restated_consolidated"),
    ]
    fail = FootingResult(
        identity="assets = equity + liabilities", page_index=5, period_end=END,
        status=FootingStatus.FAIL, left=Decimal("100.00"), right=Decimal("99.00"),
        difference=Decimal("1.00"), scope="restated_consolidated", pages=(5,),
    )  # fmt: skip
    items = conflict_items_from_footing([fail], rows)
    assert set(items[0].candidate_ids) >= {"a"}
