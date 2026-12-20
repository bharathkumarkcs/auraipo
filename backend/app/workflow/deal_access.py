"""Shared deal ownership, confidentiality, AI read-only, and audit helpers."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from re import fullmatch
from typing import Any

from sqlalchemy import Connection, Engine, or_, select
from sqlalchemy.orm import Session, sessionmaker

from app.calc.engine import Fact
from app.conflicts.detector import SCALE, scale_to_rupees
from app.errors import AppError
from app.extract.facts_common import canonical_unit_for_key, is_per_share_key
from app.models.conflicts import Conflict
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.review import User
from app.review.audit_chain import append_audit_event
from app.review.roles import CONFIDENTIALITY_MIN_ROLES, Action, Role, check_permission, is_guest_id

ID_PATTERN = r"^[A-Za-z0-9._-]+$"


def parse_roles(role_set: Sequence[str]) -> set[Role]:
    """Parse known Role enum values from a user's role_set."""
    parsed: set[Role] = set()
    for role in role_set:
        try:
            parsed.add(Role(str(role)))
        except ValueError:
            continue
    return parsed


def require_human_action(actor: User, action: Action) -> None:
    """Enforce that AI actors (including hybrid AI+human) can never execute human/write actions."""
    roles = [str(r) for r in actor.role_set]
    if Role.AI.value in roles:
        raise AppError(
            "AI_ACTOR_FORBIDDEN",
            f"AI actor is not permitted to perform {action.value}",
        )
    check_permission(roles, action)


def require_deal_access(
    db: Session,
    deal_id: str,
    actor: User,
    *,
    doc_ids: Sequence[str] = (),
) -> Deal:
    """Verify deal exists, actor may access it (own-deal for Maker), and confidentiality holds."""
    roles = [str(r) for r in actor.role_set]
    if Role.AI.value in roles:
        raise AppError("AI_ACTOR_FORBIDDEN", "AI actor is read-only and restricted", ref=deal_id)

    deal = db.get(Deal, deal_id)
    if deal is None or (is_guest_id(actor.id) and deal.created_by != actor.id):
        raise AppError("NOT_FOUND", "Deal not found", ref=deal_id)

    parsed = parse_roles(roles)
    if not parsed:
        raise AppError("ROLE_FORBIDDEN", "No valid roles assigned to actor", ref=deal_id)

    if parsed == {Role.MAKER} and deal.created_by != actor.id:
        raise AppError("ROLE_FORBIDDEN", "Maker may only access own deals", ref=deal_id)

    stmt = select(Document).where(Document.deal_id == deal_id)
    if doc_ids:
        stmt = select(Document).where(
            or_(Document.deal_id == deal_id, Document.id.in_(list(doc_ids)))
        )
    for doc in db.scalars(stmt).all():
        level = (doc.confidentiality or "").strip().upper()
        allowed = CONFIDENTIALITY_MIN_ROLES.get(level, frozenset())
        if not (parsed & allowed):
            raise AppError(
                "ROLE_FORBIDDEN",
                f"Role is not permitted to access {level or 'UNKNOWN'} deal material",
                ref=deal_id,
            )
    return deal


def record_audit_event(
    db: Session,
    *,
    deal_id: str,
    actor_id: str,
    actor_kind: str,
    action: str,
    ref_type: str,
    ref_id: str,
    before_json: dict[str, Any] | None = None,
    after_json: dict[str, Any] | None = None,
    reason: str = "",
    rule_version: str | None = None,
) -> int:
    """Append a hash-chained audit event using the session's underlying Engine."""
    bind = db.get_bind()
    engine = bind.engine if isinstance(bind, Connection) else bind
    assert isinstance(engine, Engine)
    sf = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    event = append_audit_event(
        sf,
        deal_id=deal_id,
        actor_id=actor_id,
        actor_kind=actor_kind,
        action=action,
        ref_type=ref_type,
        ref_id=ref_id,
        before_json=before_json,
        after_json=after_json,
        reason=reason,
        rule_version=rule_version,
    )
    return int(event.seq)


_UNIT_BY_SCALE = {str(int(scale)): name for name, scale in SCALE.items()}


def unit_of_candidate(unit_canonical: str | None, scale: str | None, field_key: str) -> str:
    """The unit of a stored reading.

    Order: a stored unit (unless it is a money scale on a per-share field), then the unit the
    field's meaning fixes, then the unit the printed table scale implies.
    """
    stored = (unit_canonical or "").upper()
    if stored and not (stored in SCALE and is_per_share_key(field_key)):
        return stored
    by_meaning = canonical_unit_for_key(field_key)
    if by_meaning:
        return by_meaning
    return _UNIT_BY_SCALE.get(scale or "", "UNKNOWN")


@dataclass(frozen=True)
class AcceptedFactRecord:
    accepted_value_id: str
    candidate_id: str
    field_key: str
    period_key: str
    value_decimal: Decimal | None
    value_text: str | None
    unit_canonical: str
    basis: str
    scope: str
    document_id: str | None
    file_name: str
    pdf_page_index: int
    printed_page_label: str
    source_cell: str
    as_on_date: date | None
    state: str
    period_kind: str = "STATIC"

    def as_fact(self) -> Fact:
        assert self.value_decimal is not None
        return Fact(
            self.value_decimal,
            self.accepted_value_id,
            period_kind=self.period_kind,
            basis=self.basis,
            scope=self.scope,
            unit=self.unit_canonical,
            as_on_date=self.as_on_date,
            state=self.state,
            period_key=self.period_key,
        )


def basis_and_scope(basis: str | None, scope: str | None) -> tuple[str, str]:
    """Split a combined reader scope such as "restated_consolidated" into basis and scope."""
    basis_out = (basis or "RESTATED").upper()
    scope_out = (scope or "CONSOLIDATED").upper()
    head, _, tail = scope_out.partition("_")
    if head == "RESTATED" and tail:
        return "RESTATED", tail
    return basis_out, scope_out


_LABELLED_KINDS = frozenset({"FULL_YEAR", "POINT"})


def _period_kind(key: str, candidate: FieldCandidate) -> str:
    key = key.upper()
    if key == "STATIC":
        return key
    if key.startswith("STUB") or fullmatch(r"Q[1-4]FY[0-9]{2,4}", key):
        return "STUB"
    if candidate.period_start is not None and candidate.period_end is not None:
        days = (candidate.period_end - candidate.period_start).days + 1
        if days in {365, 366}:
            return "FULL_YEAR"
        return "STUB" if 0 < days < 365 else "UNKNOWN"
    label = key.split(":", 1)[0]
    if ":" in key and label in _LABELLED_KINDS:
        return label
    return "FULL_YEAR" if fullmatch(r"FY[0-9]{2,4}", key) else "UNKNOWN"


REVIEWER_SOURCE = "Entered by reviewer"


def _source_file_name(doc: Document | None, cand: FieldCandidate) -> str:
    """The file a fact came from; a value a person typed with no document says so."""
    if doc is not None:
        return doc.filename
    return REVIEWER_SOURCE if cand.reader == "HUMAN" else "SYNTHETIC_SOURCE"


def load_accepted_facts(db: Session, deal_id: str) -> list[AcceptedFactRecord]:
    """Load only the latest ACCEPTED values per (field_key, period_key) for a deal."""
    accepted_rows = db.scalars(
        select(AcceptedValue)
        .where(AcceptedValue.deal_id == deal_id)
        .order_by(AcceptedValue.version.desc(), AcceptedValue.created_at.desc())
    ).all()
    latest_by_key: dict[tuple[str, str], AcceptedValue] = {}
    for row in accepted_rows:
        key = (row.field_key, row.period_key)
        if key not in latest_by_key:
            latest_by_key[key] = row
    if not latest_by_key:
        return []

    cand_ids = [row.candidate_id for row in latest_by_key.values() if row.candidate_id]
    cands = (
        {
            c.id: c
            for c in db.scalars(select(FieldCandidate).where(FieldCandidate.id.in_(cand_ids))).all()
        }
        if cand_ids
        else {}
    )
    doc_ids = [c.source_document_id for c in cands.values() if c.source_document_id]
    docs = (
        {d.id: d for d in db.scalars(select(Document).where(Document.id.in_(doc_ids))).all()}
        if doc_ids
        else {}
    )
    open_conflict_keys = set(
        db.scalars(
            select(Conflict.field_key).where(
                Conflict.deal_id == deal_id,
                Conflict.status == "OPEN",
            )
        ).all()
    )

    records: list[AcceptedFactRecord] = []
    for (field_key, period_key), acc in latest_by_key.items():
        if not acc.candidate_id or acc.candidate_id not in cands:
            continue
        cand = cands[acc.candidate_id]
        doc = docs.get(cand.source_document_id) if cand.source_document_id else None
        if cand.validation_status == "STALE":
            state = "STALE"
        elif field_key in open_conflict_keys:
            state = "CONFLICT"
        else:
            state = "ACCEPTED"
        unit = unit_of_candidate(cand.unit_canonical, cand.scale, field_key)
        basis, scope = basis_and_scope(cand.basis, cand.scope)
        value = cand.value_decimal
        if value is not None and unit in SCALE:
            value = scale_to_rupees(value, unit)
            unit = "INR"
        records.append(
            AcceptedFactRecord(
                accepted_value_id=acc.id,
                candidate_id=cand.id,
                field_key=field_key,
                period_key=period_key,
                value_decimal=value,
                value_text=cand.value_text,
                unit_canonical=unit,
                basis=basis,
                scope=scope,
                document_id=cand.source_document_id,
                file_name=_source_file_name(doc, cand),
                pdf_page_index=(
                    cand.pdf_page_index
                    if cand.pdf_page_index is not None and cand.pdf_page_index >= 0
                    else 0
                ),
                printed_page_label=cand.printed_page_label or "0",
                source_cell=cand.cell_id or cand.id,
                as_on_date=cand.period_end or (doc.doc_date if doc is not None else None),
                state=state,
                period_kind=_period_kind(period_key, cand),
            )
        )
    return records
