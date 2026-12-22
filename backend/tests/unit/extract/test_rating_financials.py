"""A rating rationale's key financial indicators are read with period, scope and unit, and a
figure that differs from the offer document becomes a conflict with both readings kept.

All numbers here are SYNTHETIC.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.db import create_engine_for_url
from app.extract.candidate_store import conflict_items_across_documents
from app.extract.companion_documents import read_rating_rationale
from app.extract.rating_financials import read_key_financial_indicators
from app.models.base import Base, new_uuid
from app.models.conflicts import Conflict, ConflictMember
from app.models.deals import Deal
from app.models.fields import FieldCandidate
from app.reading.companion_job import CompanionOutcome, store_outcome
from app.vault.registry import DocType
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

PAGE = """Rating Rationale
Outlook Stable
Key Financial Indicators
Consolidated Numbers
As on / for the period ended March 31 2026 2025
Operating income Rs crore 300.10 410.20
Reported profit after tax Rs crore 44.40 61.20
PAT margins % 14.80 14.92
Any other information: Not applicable
"""


@pytest.mark.unit
def test_reads_profit_after_tax_per_period_with_scope_unit_and_page() -> None:
    figures = read_key_financial_indicators(["cover page", PAGE])
    assert [(f.key, f.value, f.unit, f.period_key, f.scope, f.page_index) for f in figures] == [
        ("fin.pat", Decimal("44.40"), "INR crore", "FULL_YEAR:2026-03-31", "consolidated", 1),
        ("fin.pat", Decimal("61.20"), "INR crore", "FULL_YEAR:2025-03-31", "consolidated", 1),
    ]
    assert figures[0].quote.startswith("Reported profit after tax")


@pytest.mark.unit
def test_rows_with_another_definition_are_not_mapped() -> None:
    keys = {f.key for f in read_key_financial_indicators([PAGE])}
    assert keys == {"fin.pat"}  # "operating income" is not revenue from operations


@pytest.mark.unit
def test_a_row_without_one_value_per_period_is_not_read() -> None:
    page = PAGE.replace("44.40 61.20", "44.40")
    assert read_key_financial_indicators([page]) == []


@pytest.mark.unit
def test_no_table_no_figures() -> None:
    assert read_key_financial_indicators(["Reported profit after tax Rs crore 1.00 2.00"]) == []


@pytest.mark.unit
def test_rating_reader_returns_the_figures_beside_the_rating_fields() -> None:
    found = read_rating_rationale([PAGE], document_id="rr")
    pat = [c for c in found if c.key == "fin.pat"]
    assert [(c.decimal_value, c.period, c.scope, c.detector_unit()) for c in pat] == [
        (Decimal("44.40"), "FULL_YEAR:2026-03-31", "consolidated", "CRORE"),
        (Decimal("61.20"), "FULL_YEAR:2025-03-31", "consolidated", "CRORE"),
    ]


FY26 = "FULL_YEAR:2026-03-31"


def _row(
    value: str,
    unit: str | None,
    *,
    reader: str = "A",
    period: str = FY26,
    scope: str | None = "restated_consolidated",
    page: int = 10,
) -> FieldCandidate:
    end = None if period == "STATIC" else date.fromisoformat(period.rsplit(":", 1)[-1])
    return FieldCandidate(
        id=new_uuid(), deal_id="d1", field_key="fin.pat", value_decimal=Decimal(value),
        unit_canonical=unit, period_key=period, period_end=end, scope=scope,
        source_document_id="doc", pdf_page_index=page, reader=reader,
    )  # fmt: skip


@pytest.mark.unit
def test_a_different_figure_is_one_conflict_with_both_readings_in_rupees() -> None:
    offer = _row("420.00", "MILLION", page=90)
    other = _row("44.40", "CRORE", reader="RULE", scope="consolidated", page=2)
    items = conflict_items_across_documents([other], [offer])
    assert len(items) == 1
    item = items[0]
    assert (item.kind, item.field_key, item.period_key) == ("VALUE", "fin.pat", other.period_key)
    assert (item.value_a, item.value_b) == (Decimal("420000000"), Decimal("444000000"))
    assert (item.page_a, item.page_b) == (90, 2)
    assert item.candidate_ids == (offer.id, other.id)


@pytest.mark.unit
def test_the_same_figure_in_another_unit_is_not_a_conflict() -> None:
    offer = _row("444.00", "MILLION")
    other = _row("44.40", "CRORE", reader="RULE", scope="consolidated")
    assert conflict_items_across_documents([other], [offer]) == []


@pytest.mark.unit
def test_rounding_of_the_less_precise_value_is_not_a_conflict() -> None:
    offer = _row("444.04", "MILLION")  # 44.404 crore prints as 44.40
    other = _row("44.40", "CRORE", reader="RULE", scope="consolidated")
    assert conflict_items_across_documents([other], [offer]) == []


@pytest.mark.unit
def test_other_period_scope_or_unitless_rows_are_not_compared() -> None:
    other = _row("44.40", "CRORE", reader="RULE", scope="consolidated")
    offers = [
        _row("420.00", "MILLION", period="FULL_YEAR:2025-03-31"),
        _row("420.00", "MILLION", scope="restated_standalone"),
        _row("420.00", None),
    ]
    assert conflict_items_across_documents([other], offers) == []
    static = _row("44.40", "CRORE", reader="RULE", period="STATIC", scope=None)
    assert conflict_items_across_documents([static], [_row("420.00", "MILLION")]) == []


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'rr.db'}")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as s:
        s.add(Deal(id="d1", name="SYNTHETIC", issuer="SYNTHETIC", board="MAINBOARD",
                   created_by="u"))  # fmt: skip
        s.commit()
        yield s


@pytest.mark.unit
def test_storing_a_rating_rationale_files_the_conflict_with_the_offer_figure(
    session: Session,
) -> None:
    offer = _row("420.00", "MILLION", page=90)
    offer.source_document_id = None
    session.add(offer)
    session.flush()
    found = [c for c in read_rating_rationale([PAGE], document_id="rr") if c.status == "FOUND"]
    outcome = CompanionOutcome(DocType.RATING_RATIONALE, tuple(found), ())
    rows = store_outcome(session, "d1", None, outcome)  # type: ignore[arg-type]
    session.commit()
    pat = [r for r in rows if r.field_key == "fin.pat"]
    assert {(r.period_key, r.scope, r.unit_canonical, r.scale) for r in pat} == {
        ("FULL_YEAR:2026-03-31", "consolidated", "CRORE", "10000000"),
        ("FULL_YEAR:2025-03-31", "consolidated", "CRORE", "10000000"),
    }
    conflicts = session.scalars(select(Conflict).where(Conflict.deal_id == "d1")).all()
    assert [(c.field_key, c.kind, c.status) for c in conflicts] == [("fin.pat", "VALUE", "OPEN")]
    members = session.scalars(select(ConflictMember.candidate_id)).all()
    fy26 = next(r for r in pat if r.period_key == "FULL_YEAR:2026-03-31")
    assert set(members) == {offer.id, fy26.id}
