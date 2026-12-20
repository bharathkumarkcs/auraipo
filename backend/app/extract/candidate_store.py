"""Candidate store, agreement between sources, and conflict items (T1; no AI, Decimal only).

Several candidates per field are kept side by side (rule extractor, Reader A, Reader B, human).
Nothing is overwritten and nothing is chosen here: a disagreement or a footing failure becomes a
conflict item for the human queue.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.conflicts.detector import SCALE
from app.extract.conflict_items import ConflictItemDetail
from app.extract.financials import Candidate
from app.extract.footing import IDENTITIES, FootingResult, FootingStatus
from app.models.base import new_uuid, utc_now
from app.models.conflicts import Conflict, ConflictMember
from app.models.fields import FieldCandidate

READERS = frozenset({"RULE", "A", "B", "HUMAN"})
UNIT_BY_SCALE = {int(scale): name for name, scale in SCALE.items()}
STATIC = "STATIC"
READER_ORDER = {"HUMAN": 0, "RULE": 1, "A": 2, "B": 3}


class Agreement(StrEnum):
    AGREE = "AGREE"
    DISAGREE = "DISAGREE"
    SINGLE_SOURCE = "SINGLE_SOURCE"


@dataclass(frozen=True)
class AgreementResult:
    field_key: str
    period_key: str
    scope: str | None
    status: Agreement
    rows: tuple[FieldCandidate, ...]


class CrossFailureLike(Protocol):
    @property
    def identity(self) -> str: ...
    @property
    def period_end(self) -> date | None: ...
    @property
    def scope(self) -> str | None: ...
    @property
    def left(self) -> Decimal | None: ...
    @property
    def right(self) -> Decimal | None: ...
    @property
    def difference(self) -> Decimal | None: ...
    @property
    def reason(self) -> str: ...
    @property
    def terms(self) -> tuple[tuple[str, date | None, str | None], ...]: ...


@dataclass(frozen=True)
class ConflictItem:
    kind: str  # VALUE | FOOTING | CROSSCHECK
    field_key: str
    period_key: str
    scope: str | None
    page_a: int | None
    page_b: int | None
    value_a: Decimal | None
    value_b: Decimal | None
    detail: str
    candidate_ids: tuple[str, ...] = ()


def period_key_of(period_end: date | None) -> str:
    return STATIC if period_end is None else period_end.isoformat()


def same_period(row: FieldCandidate, period: str) -> bool:
    """A stored row's period matches a bare period key ("2026-03-31" or STATIC); the reading
    pipeline stores prefixed keys ("FULL_YEAR:2026-03-31"), so compare the date part."""
    return row.period_key == period or row.period_key.rsplit(":", 1)[-1] == period


def store_candidates(
    session: Session, *, deal_id: str, document_id: str | None, reader: str,
    basis: str | None, candidates: Sequence[Candidate],
) -> list[FieldCandidate]:  # fmt: skip
    """Add one row per candidate; the caller commits. A nil stays NULL, never zero."""
    if reader not in READERS:
        raise ValueError("reader must be one of RULE, A, B, HUMAN")
    rows: list[FieldCandidate] = []
    for c in candidates:
        rows.append(
            FieldCandidate(
                id=new_uuid(), deal_id=deal_id, field_key=c.key, value_decimal=c.value,
                unit_canonical=UNIT_BY_SCALE.get(c.unit_scale) if c.unit_scale else None,
                scale=None if c.unit_scale is None else str(c.unit_scale),
                period_key=period_key_of(c.period_end), period_end=c.period_end,
                basis=basis, scope=c.scope, source_document_id=document_id,
                pdf_page_index=c.page_index,
                bbox=None if c.bbox is None else [str(v) for v in c.bbox],
                reader=reader, confidence=c.confidence, validation_status="PENDING",
                created_at=utc_now(),
            )
        )  # fmt: skip
    session.add_all(rows)
    session.flush()
    return rows


def _canonical(row: FieldCandidate) -> Decimal | None:
    if row.value_decimal is None:
        return None
    return row.value_decimal * SCALE.get(row.unit_canonical or "INR", Decimal(1))


def _source(row: FieldCandidate) -> tuple[str, str | None, int | None]:
    return (row.reader, row.source_document_id, row.pdf_page_index)


def assess_agreement(rows: Sequence[FieldCandidate]) -> list[AgreementResult]:
    """Per field, period and scope: do the distinct sources print the same value?"""
    groups: dict[tuple[str, str, str | None], list[FieldCandidate]] = defaultdict(list)
    for row in rows:
        groups[(row.field_key, row.period_key, row.scope)].append(row)
    results: list[AgreementResult] = []
    for (key, period, scope), members in sorted(groups.items(), key=lambda g: str(g[0])):
        if len({_source(r) for r in members}) < 2:
            status = Agreement.SINGLE_SOURCE
        else:
            values = {_canonical(r) for r in members}
            status = Agreement.AGREE if len(values) == 1 else Agreement.DISAGREE
        ordered = sorted(
            members,
            key=lambda r: (READER_ORDER.get(r.reader, 9), r.pdf_page_index or 0),
        )
        results.append(AgreementResult(key, period, scope, status, tuple(ordered)))
    return results


def conflict_items_from_agreement(
    results: Sequence[AgreementResult],
) -> list[ConflictItem]:
    items: list[ConflictItem] = []
    for res in results:
        if res.status is not Agreement.DISAGREE:
            continue
        first = res.rows[0]
        other = next(r for r in res.rows if _canonical(r) != _canonical(first))
        items.append(
            ConflictItem(
                kind="VALUE", field_key=res.field_key, period_key=res.period_key, scope=res.scope,
                page_a=first.pdf_page_index, page_b=other.pdf_page_index,
                value_a=first.value_decimal, value_b=other.value_decimal,
                detail=f"{first.reader} and {other.reader} print different values",
                candidate_ids=(first.id, other.id),
            )
        )  # fmt: skip
    return items


_ISO_DATE_TEXT = re.compile(r"\d{4}-\d{2}-\d{2}")


def _date_of(row: FieldCandidate) -> str | None:
    """The ISO date a candidate prints, or None when it is not a date value."""
    text = (row.value_text or "").strip()
    return text if row.value_decimal is None and _ISO_DATE_TEXT.fullmatch(text) else None


def conflict_items_from_dates(rows: Sequence[FieldCandidate]) -> list[ConflictItem]:
    """One item per field, period and scope where two documents print different dates.

    Dates are compared as written in ISO form (the readers normalise the printed form), never
    chosen between. A date in only one document, or the same date twice, raises nothing.
    """
    groups: dict[tuple[str, str, str | None], list[FieldCandidate]] = defaultdict(list)
    for row in rows:
        if _date_of(row) is not None and row.source_document_id is not None:
            groups[(row.field_key, row.period_key, row.scope)].append(row)
    items: list[ConflictItem] = []
    for (key, period, scope), members in sorted(groups.items(), key=lambda g: str(g[0])):
        ordered = sorted(
            members,
            key=lambda r: (
                READER_ORDER.get(r.reader, 9),
                r.source_document_id or "",
                r.pdf_page_index or 0,
            ),
        )
        first = ordered[0]
        other = next(
            (
                r
                for r in ordered
                if r.source_document_id != first.source_document_id
                and _date_of(r) != _date_of(first)
            ),
            None,
        )
        if other is None:
            continue
        items.append(
            ConflictItem(
                kind="VALUE", field_key=key, period_key=period, scope=scope,
                page_a=first.pdf_page_index, page_b=other.pdf_page_index,
                value_a=None, value_b=None,
                detail=(
                    "two documents print different dates: "
                    f"{_date_of(first)} and {_date_of(other)}"
                ),
                candidate_ids=(first.id, other.id),
            )
        )  # fmt: skip
    return items


def _anchor_key(left: tuple[str, ...], right: tuple[str, ...]) -> str:
    return right[0] if len(left) > 1 and len(right) == 1 else left[0]


def conflict_items_from_footing(
    results: Sequence[FootingResult], rows: Sequence[FieldCandidate] = ()
) -> list[ConflictItem]:
    """One item per FAIL. PASS and NOT_CHECKED raise nothing (NOT_CHECKED is shown, not hidden)."""
    identities = {name: (left, right) for name, left, right in IDENTITIES}
    items: list[ConflictItem] = []
    for res in results:
        if res.status is not FootingStatus.FAIL:
            continue
        if res.identity in identities:
            left, right = identities[res.identity]
            terms = {*left, *right}
            field_key = _anchor_key(left, right)
        else:
            terms = set(res.inputs)
            field_key = res.identity
        period = period_key_of(res.period_end)
        ids = tuple(
            r.id for r in rows
            if r.field_key in terms and same_period(r, period) and r.scope == res.scope
        )  # fmt: skip
        pages = res.pages or (res.page_index,)
        items.append(
            ConflictItem(
                kind="FOOTING", field_key=field_key, period_key=period,
                scope=res.scope, page_a=pages[0], page_b=pages[-1],
                value_a=res.left, value_b=res.right,
                detail=f"{res.identity}: difference {res.difference}", candidate_ids=ids,
            )
        )  # fmt: skip
    return items


def conflict_items_from_cross_failures(
    failures: Sequence[CrossFailureLike], rows: Sequence[FieldCandidate] = ()
) -> list[ConflictItem]:
    """One exception per failed cross-section check, listing the candidates it involves."""
    items: list[ConflictItem] = []
    for fail in failures:
        period = period_key_of(fail.period_end)
        terms = {key for key, _, _ in fail.terms}
        ids = tuple(
            r.id
            for r in rows
            if r.field_key.split("[", 1)[0] in terms
            and same_period(r, period)
            and r.scope == fail.scope
        )
        detail = f"cross-check {fail.identity}: " + (
            f"difference {fail.difference}" if fail.difference is not None else fail.reason
        )
        items.append(
            ConflictItem(
                kind="CROSSCHECK", field_key=sorted(terms)[0] if terms else fail.identity,
                period_key=period, scope=fail.scope, page_a=None, page_b=None,
                value_a=fail.left, value_b=fail.right, detail=detail, candidate_ids=ids,
            )
        )  # fmt: skip
    return items


class DisagreementLike(Protocol):
    @property
    def key(self) -> str: ...
    @property
    def period_end(self) -> date | None: ...
    @property
    def page_index0(self) -> int: ...
    @property
    def first_value(self) -> Decimal | None: ...
    @property
    def second_value(self) -> Decimal: ...


def conflict_items_from_second_reader(
    disagreements: Sequence[DisagreementLike], rows: Sequence[FieldCandidate] = ()
) -> list[ConflictItem]:
    """One exception per value the blind second reader read differently on the same page."""
    items: list[ConflictItem] = []
    for d in disagreements:
        period = period_key_of(d.period_end)
        ids = tuple(
            r.id
            for r in rows
            if r.field_key.split("[", 1)[0] in (d.key, "cf.net_cash_operating")
            and same_period(r, period)
            and r.pdf_page_index == d.page_index0 + 1  # stored rows are 1-based
        )
        items.append(
            ConflictItem(
                kind="SECOND_READER", field_key=d.key, period_key=period, scope=None,
                page_a=d.page_index0, page_b=d.page_index0, value_a=d.first_value,
                value_b=d.second_value,
                detail="table reader and text-line reader disagree on the same page",
                candidate_ids=ids,
            )
        )  # fmt: skip
    return items


def file_conflict_items(
    session: Session, *, deal_id: str, items: Sequence[ConflictItem]
) -> list[str]:
    """Open one conflict per new item (an identical OPEN item is skipped); caller commits."""
    created: list[str] = []
    for item in items:
        known = session.execute(
            select(ConflictItemDetail)
            .join(Conflict, Conflict.id == ConflictItemDetail.conflict_id)
            .where(
                ConflictItemDetail.deal_id == deal_id, ConflictItemDetail.kind == item.kind,
                ConflictItemDetail.field_key == item.field_key,
                ConflictItemDetail.period_key == item.period_key, Conflict.status == "OPEN",
            )
        ).scalars().all()  # fmt: skip
        if any(
            d.scope == item.scope
            and d.value_a == item.value_a
            and d.value_b == item.value_b
            and (item.value_a is not None or item.value_b is not None or d.detail == item.detail)
            for d in known
        ):
            continue
        conflict = Conflict(id=new_uuid(), deal_id=deal_id, field_key=item.field_key,
                            kind=item.kind,
                            status="OPEN", detected_at=utc_now(), created_at=utc_now())  # fmt: skip
        session.add(conflict)
        session.flush()
        for rank, cid in enumerate(item.candidate_ids, start=1):
            session.add(ConflictMember(conflict_id=conflict.id, candidate_id=cid, ladder_rank=rank,
                                       note="", created_at=utc_now()))  # fmt: skip
        session.add(
            ConflictItemDetail(
                conflict_id=conflict.id, deal_id=deal_id, kind=item.kind, field_key=item.field_key,
                period_key=item.period_key, scope=item.scope, page_a=item.page_a,
                page_b=item.page_b, value_a=item.value_a, value_b=item.value_b, detail=item.detail,
            )
        )  # fmt: skip
        created.append(conflict.id)
    session.flush()
    return created
