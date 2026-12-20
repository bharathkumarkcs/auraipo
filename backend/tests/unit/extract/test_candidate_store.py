"""T1: several candidates per field, agreement between sources, structured conflict items."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.db import create_engine_for_url
from app.extract.candidate_store import (
    Agreement,
    assess_agreement,
    conflict_items_from_agreement,
    conflict_items_from_footing,
    file_conflict_items,
    store_candidates,
)
from app.extract.conflict_items import ConflictItemDetail
from app.extract.financials import Candidate, Statement
from app.extract.footing import FootingResult, FootingStatus
from app.models.base import Base, new_uuid
from app.models.conflicts import Conflict, ConflictMember
from app.models.deals import Deal
from app.models.fields import FieldCandidate
from app.reading.types import PeriodKind
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

END = date(2026, 3, 31)


@pytest.fixture
def session(tmp_path: Path) -> Iterator[Session]:
    engine = create_engine_for_url(f"sqlite:///{tmp_path / 'store.db'}")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as s:
        s.add(
            Deal(
                id="d1",
                name="SYNTHETIC",
                issuer="SYNTHETIC",
                board="MAINBOARD",
                created_by="u",
            )
        )
        s.commit()
        yield s


BOX = (Decimal("1.0"), Decimal("2.0"), Decimal("3.0"), Decimal("4.0"))


def cand(key: str = "fin.pat", value: str | None = "10.50", page: int = 5,
         scale: int | None = 10_000_000, scope: str | None = "restated_consolidated",
         box: tuple[Decimal, Decimal, Decimal, Decimal] | None = BOX) -> Candidate:  # fmt: skip
    return Candidate(
        key=key, label=key, value=None if value is None else Decimal(value),
        is_nil=value is None, period_end=END, period_kind=PeriodKind.FULL_YEAR, page_index=page,
        row_top=Decimal(2), unit_scale=scale, scope=scope, statement=Statement.PNL,
        raw=value or "-", bbox=box,
    )  # fmt: skip


@pytest.mark.unit
def test_store_keeps_every_candidate_with_page_box_unit_period_basis(
    session: Session,
) -> None:
    rows = store_candidates(
        session, deal_id="d1", document_id=None, reader="RULE", basis="RESTATED",
        candidates=[cand(page=5), cand(page=40, value="10.50")],
    )  # fmt: skip
    session.commit()
    stored = session.scalars(select(FieldCandidate)).all()
    assert len(stored) == len(rows) == 2
    first = stored[0]
    assert (first.reader, first.pdf_page_index, first.bbox) == (
        "RULE",
        5,
        ["1.0", "2.0", "3.0", "4.0"],
    )
    assert (first.unit_canonical, first.period_key, first.basis) == (
        "CRORE", "2026-03-31", "RESTATED",
    )  # fmt: skip
    assert first.scope == "restated_consolidated"
    assert first.value_decimal == Decimal("10.50")


@pytest.mark.unit
def test_nil_is_stored_as_null_never_zero(session: Session) -> None:
    store_candidates(session, deal_id="d1", document_id=None, reader="RULE", basis=None,
                     candidates=[cand(value=None)])  # fmt: skip
    session.commit()
    assert session.scalars(select(FieldCandidate)).one().value_decimal is None


@pytest.mark.unit
def test_unknown_reader_is_refused(session: Session) -> None:
    with pytest.raises(ValueError):
        store_candidates(session, deal_id="d1", document_id=None, reader="GPT", basis=None,
                         candidates=[cand()])  # fmt: skip


@pytest.mark.unit
def test_agreement_agree_disagree_single(session: Session) -> None:
    store_candidates(session, deal_id="d1", document_id=None, reader="RULE", basis=None,
                     candidates=[cand("fin.pat", "10.50", 5), cand("fin.pbt", "14.00", 5),
                                 cand("fin.other_income", "1.00", 5)])  # fmt: skip
    store_candidates(session, deal_id="d1", document_id=None, reader="B", basis=None,
                     candidates=[cand("fin.pat", "10.50", 5),
                                 cand("fin.pbt", "14.10", 5)])  # fmt: skip
    session.commit()
    result = {
        a.field_key: a for a in assess_agreement(session.scalars(select(FieldCandidate)).all())
    }
    assert result["fin.pat"].status is Agreement.AGREE
    assert result["fin.pbt"].status is Agreement.DISAGREE
    assert result["fin.other_income"].status is Agreement.SINGLE_SOURCE


@pytest.mark.unit
def test_values_in_different_units_compare_after_scaling(session: Session) -> None:
    store_candidates(session, deal_id="d1", document_id=None, reader="RULE", basis=None,
                     candidates=[cand("fin.pat", "10.50", scale=10_000_000)])  # fmt: skip
    store_candidates(session, deal_id="d1", document_id=None, reader="B", basis=None,
                     candidates=[cand("fin.pat", "105000000", scale=1)])  # fmt: skip
    session.commit()
    (result,) = assess_agreement(session.scalars(select(FieldCandidate)).all())
    assert result.status is Agreement.AGREE


@pytest.mark.unit
def test_disagreement_becomes_a_conflict_item_with_page_and_both_values(
    session: Session,
) -> None:
    store_candidates(session, deal_id="d1", document_id=None, reader="RULE", basis=None,
                     candidates=[cand("fin.pbt", "14.00", 5)])  # fmt: skip
    store_candidates(session, deal_id="d1", document_id=None, reader="B", basis=None,
                     candidates=[cand("fin.pbt", "14.10", 48)])  # fmt: skip
    session.commit()
    rows = session.scalars(select(FieldCandidate)).all()
    (item,) = conflict_items_from_agreement(assess_agreement(rows))
    assert (item.kind, item.field_key, item.page_a, item.page_b) == (
        "VALUE",
        "fin.pbt",
        5,
        48,
    )
    assert {item.value_a, item.value_b} == {Decimal("14.00"), Decimal("14.10")}
    created = file_conflict_items(session, deal_id="d1", items=[item])
    again = file_conflict_items(session, deal_id="d1", items=[item])
    session.commit()
    assert (len(created), again) == (1, [])
    conflict = session.scalars(select(Conflict)).one()
    assert (conflict.kind, conflict.status, conflict.field_key) == (
        "VALUE",
        "OPEN",
        "fin.pbt",
    )
    assert len(session.scalars(select(ConflictMember)).all()) == 2
    detail = session.scalars(select(ConflictItemDetail)).one()
    assert (detail.page_a, detail.page_b, detail.value_a) == (5, 48, Decimal("14.00"))


@pytest.mark.unit
def test_footing_fail_becomes_a_conflict_item_and_pass_does_not(
    session: Session,
) -> None:
    fail = FootingResult(identity="assets = equity + liabilities", page_index=91,
                         period_end=END, status=FootingStatus.FAIL, left=Decimal("100.00"),
                         right=Decimal("99.00"), difference=Decimal("1.00"),
                         scope="restated_consolidated", pages=(91, 92))  # fmt: skip
    ok = fail.model_copy(update={"status": FootingStatus.PASS})
    nc = fail.model_copy(update={"status": FootingStatus.NOT_CHECKED})
    items = conflict_items_from_footing([fail, ok, nc])
    assert len(items) == 1
    item = items[0]
    assert (item.kind, item.field_key, item.page_a, item.page_b) == (
        "FOOTING", "bs.total_assets", 91, 92,
    )  # fmt: skip
    assert (item.value_a, item.value_b) == (Decimal("100.00"), Decimal("99.00"))
    file_conflict_items(session, deal_id="d1", items=items)
    session.commit()
    assert session.scalars(select(Conflict)).one().kind == "FOOTING"
    assert new_uuid()
