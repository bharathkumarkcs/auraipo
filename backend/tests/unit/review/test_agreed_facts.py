"""'Accept all agreed facts' accepts only facts whose readings agree and that nothing flags.

All values are SYNTHETIC.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.models.base import new_uuid
from app.models.fields import FieldCandidate
from app.review.agreed_facts import select_agreed

FY = "FULL_YEAR:2026-03-31"


def row(key: str, value: str | None, *, reader: str = "A", unit: str | None = "MILLION",
        period: str = FY, page: int = 10, text: str | None = None,
        status: str = "PENDING") -> FieldCandidate:  # fmt: skip
    return FieldCandidate(
        id=new_uuid(), deal_id="d", field_key=key,
        value_decimal=None if value is None else Decimal(value), value_text=text,
        unit_canonical=unit, period_key=period, reader=reader, pdf_page_index=page,
        validation_status=status, scope="restated_consolidated",
    )  # fmt: skip


@pytest.mark.unit
def test_agreeing_readings_give_one_pick_from_the_text_layer_with_a_unit() -> None:
    rows = [row("fin.pat", "10.0", unit=None, page=3), row("fin.pat", "10.00", page=90)]
    sel = select_agreed(rows, blocked=set(), decided=set())
    assert [(p.field_key, p.pdf_page_index) for p in sel.picks] == [("fin.pat", 90)]


@pytest.mark.unit
def test_same_amount_in_other_units_agrees() -> None:
    rows = [row("fin.pat", "100"), row("fin.pat", "10", unit="CRORE", reader="RULE")]
    assert len(select_agreed(rows, blocked=set(), decided=set()).picks) == 1


@pytest.mark.unit
def test_disagreement_conflict_scan_only_and_decided_facts_are_left() -> None:
    rows = [
        row("fin.pat", "10"),
        row("fin.pat", "11"),  # disagree
        row("fin.revenue", "50"),  # open conflict
        row("issue.lot_size", "21", reader="OCR", unit="SHARES", period="STATIC"),  # scan only
        row("fin.ebitda", "7"),  # already decided
        row("fin.tax", "2", status="NOT_DISCLOSED"),  # not a reading to accept
    ]
    sel = select_agreed(rows, blocked={("fin.revenue", FY)}, decided={("fin.ebitda", FY)})
    assert sel.picks == []
    assert dict(sel.left) == {
        "readings disagree": 1, "open conflict": 1,
        "only from a scan or an AI suggestion": 1, "already decided": 1,
    }  # fmt: skip


@pytest.mark.unit
def test_a_scan_that_agrees_with_the_text_layer_is_accepted_from_the_text_layer() -> None:
    rows = [row("issue.lot_size", "21", reader="OCR", unit="SHARES", period="STATIC"),
            row("issue.lot_size", "21", reader="RULE", unit="SHARES", period="STATIC")]  # fmt: skip
    picks = select_agreed(rows, blocked=set(), decided=set()).picks
    assert [p.reader for p in picks] == ["RULE"]
