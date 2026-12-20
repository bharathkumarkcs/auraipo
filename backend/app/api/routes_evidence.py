"""T2 Evidence Map API: field tree, candidates, accept, correct, mark "not available".

Human roles write; the AI actor and read-only roles never do. Every change is a new version of
`accepted_values` (never an update) followed by a hash-chained audit event. A deal is visible to
its creator and to oversight roles; a candidate whose source document is above the user's
confidentiality level is hidden. No value is chosen by the system.
"""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deal_access import (
    acting_user,
    confidentiality_by_doc,
    deal_for,
    is_visible,
    role_names,
    writer_and_deal,
)
from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.extract import conflict_items as _conflict_items  # noqa: F401  (registers its table)
from app.models.base import utc_now
from app.models.deals import Deal
from app.models.documents import Block, Cell, Table
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.review import User
from app.review.audit_chain import append_audit_event

router = APIRouter(prefix="/api/v1/deals/{deal_id}/evidence", tags=["evidence"])

MIN_REASON_CHARS = 10
PLAIN_DECIMAL = re.compile(r"^-?\d{1,28}(\.\d{1,10})?$")
HUMAN_READER = "HUMAN"


class AcceptBody(BaseModel):
    candidate_id: str = Field(min_length=1, max_length=64)
    period_key: str = Field(default="STATIC", min_length=1, max_length=32)
    reason: str = Field(default="", max_length=2000)


class CorrectBody(BaseModel):
    value: str = Field(min_length=1, max_length=64)
    unit: str = Field(min_length=1, max_length=32)
    period_key: str = Field(default="STATIC", min_length=1, max_length=32)
    reason: str = Field(max_length=2000)
    # The reading being corrected: the correction keeps its file, page, basis and scope.
    from_candidate_id: str | None = Field(
        default=None, min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$"
    )


def _corrected_source(
    db: Session, deal_id: str, field_key: str, candidate_id: str | None
) -> dict[str, Any]:
    """Where the corrected reading was printed, so the person's value keeps its page."""
    if candidate_id is None:
        return {}
    src = db.get(FieldCandidate, candidate_id)
    if src is None or src.deal_id != deal_id or src.field_key != field_key:
        raise AppError("NOT_FOUND", "The reading being corrected was not found for this fact")
    return {
        "source_document_id": src.source_document_id,
        "pdf_page_index": src.pdf_page_index,
        "printed_page_label": src.printed_page_label,
        "basis": src.basis,
        "scope": src.scope,
        "period_start": src.period_start,
        "period_end": src.period_end,
    }


class NotAvailableBody(BaseModel):
    period_key: str = Field(default="STATIC", min_length=1, max_length=32)
    reason: str = Field(max_length=2000)


def _clean_reason(reason: str, *, required: bool) -> str:
    text = reason.strip()
    if required and len(text) < MIN_REASON_CHARS:
        raise AppError("REASON_REQUIRED", f"A reason of at least {MIN_REASON_CHARS} characters")
    return text


def _candidate_json(cand: FieldCandidate) -> dict[str, Any]:
    return {
        "candidate_id": cand.id,
        "field_key": cand.field_key,
        "reader": cand.reader,
        "value": None if cand.value_decimal is None else str(cand.value_decimal),
        "value_text": cand.value_text,
        "unit": cand.unit_canonical,
        "period_key": cand.period_key,
        "basis": cand.basis,
        "source_document_id": cand.source_document_id,
        "page": cand.pdf_page_index,
        "bbox": cand.bbox,
        "confidence": str(cand.confidence),
        "validation_status": cand.validation_status,
    }


def _latest_accepted(
    db: Session, deal_id: str, field_key: str, period_key: str
) -> AcceptedValue | None:
    return db.scalars(
        select(AcceptedValue)
        .where(
            AcceptedValue.deal_id == deal_id,
            AcceptedValue.field_key == field_key,
            AcceptedValue.period_key == period_key,
        )
        .order_by(AcceptedValue.version.desc())
        .limit(1)
    ).first()


def _accepted_json(row: AcceptedValue | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "accepted_value_id": row.id,
        "version": row.version,
        "candidate_id": row.candidate_id,
        "not_available": row.candidate_id is None,
        "reason": row.reason,
        "accepted_by": row.accepted_by,
    }


def _record(
    request: Request, db: Session, deal: Deal, actor: User, *, field_key: str, period_key: str,
    candidate_id: str | None, reason: str, action: str,
) -> dict[str, Any]:  # fmt: skip
    """Write the next accepted version, commit it, then append the audit event."""
    prior = _latest_accepted(db, deal.id, field_key, period_key)
    before = _accepted_json(prior)
    row = AcceptedValue(
        deal_id=deal.id, field_key=field_key, period_key=period_key, candidate_id=candidate_id,
        accepted_by=actor.id, accepted_at=utc_now(), reason=reason or None,
        supersedes_id=None if prior is None else prior.id,
        version=1 if prior is None else prior.version + 1,
    )  # fmt: skip
    db.add(row)
    db.commit()
    after = _accepted_json(row)
    append_audit_event(
        request.app.state.session_factory,
        deal_id=deal.id, actor_id=actor.id, actor_kind="USER", action=action,
        ref_type="accepted_value", ref_id=row.id, before_json=before,
        after_json={"field_key": field_key, "period_key": period_key, **(after or {})},
        reason=reason,
    )  # fmt: skip
    return {"field_key": field_key, "period_key": period_key, **(after or {})}


@router.get("/fields")
def field_tree(
    deal_id: str, request: Request, db: Annotated[Session, Depends(get_db)]
) -> dict[str, Any]:
    actor = acting_user(db, request)
    deal_for(db, deal_id, actor, write=False)
    roles, levels = role_names(actor), confidentiality_by_doc(db, deal_id)
    cands = db.scalars(select(FieldCandidate).where(FieldCandidate.deal_id == deal_id)).all()
    grouped: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
    for cand in cands:
        grouped[(cand.field_key, cand.period_key)][0 if is_visible(cand, levels, roles) else 1] += 1
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for (key, period), (shown, hidden) in sorted(grouped.items()):
        accepted = _latest_accepted(db, deal_id, key, period)
        state = "OPEN" if accepted is None else (
            "NOT_AVAILABLE" if accepted.candidate_id is None else "ACCEPTED"
        )  # fmt: skip
        groups[key.split(".", 1)[0]].append(
            {"field_key": key, "period_key": period, "candidate_count": shown,
             "hidden_by_confidentiality": hidden, "state": state,
             "accepted": _accepted_json(accepted)}
        )  # fmt: skip
    tree = [{"group": name, "fields": fields} for name, fields in sorted(groups.items())]
    return make_envelope({"deal_id": deal_id, "groups": tree})


@router.get("/candidates/{candidate_id}/table-evidence")
def candidate_table_evidence(
    deal_id: str,
    candidate_id: str,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:
    """Return page number, table bounding box, and cell details for a table candidate."""
    actor = acting_user(db, request)
    deal = deal_for(db, deal_id, actor, write=False)
    cand = db.get(FieldCandidate, candidate_id)
    if cand is None or cand.deal_id != deal.id:
        raise AppError("NOT_FOUND", "Candidate not found")
    if not is_visible(cand, confidentiality_by_doc(db, deal.id), role_names(actor)):
        raise AppError("ROLE_FORBIDDEN", "Source document is above your confidentiality level")
    if cand.table_id is None:
        raise AppError("NOT_FOUND", "Candidate has no table evidence")
    table = db.get(Table, cand.table_id)
    if table is None:
        raise AppError("NOT_FOUND", "Referenced table was not found")
    cell = db.get(Cell, cand.cell_id) if cand.cell_id is not None else None
    block = db.get(Block, table.block_id) if table.block_id is not None else None
    table_box = list(block.bbox) if block is not None and block.bbox else None
    if table_box is None:
        cells = db.scalars(select(Cell).where(Cell.table_id == table.id)).all()
        boxes = [c.bbox for c in cells if len(c.bbox) == 4]
        if boxes:
            table_box = [
                min(b[0] for b in boxes),
                min(b[1] for b in boxes),
                max(b[2] for b in boxes),
                max(b[3] for b in boxes),
            ]
        elif cand.bbox:
            table_box = list(cand.bbox)
    cell_payload = (
        {
            "cell_id": cell.id,
            "row": cell.row,
            "col": cell.col,
            "row_label": cell.row_label,
            "col_label": cell.col_label,
            "text": cell.text,
            "bbox": cell.bbox,
        }
        if cell is not None
        else {"cell_id": cand.cell_id, "bbox": cand.bbox}
    )
    return make_envelope(
        {
            "candidate_id": cand.id,
            "field_key": cand.field_key,
            "page": cand.pdf_page_index,
            "table_id": table.id,
            "table_box": table_box,
            "cell": cell_payload,
        }
    )


@router.get("/fields/{field_key}/candidates")
def field_candidates(
    deal_id: str, field_key: str, request: Request, db: Annotated[Session, Depends(get_db)],
    period_key: str | None = None,
) -> dict[str, Any]:  # fmt: skip
    actor = acting_user(db, request)
    deal_for(db, deal_id, actor, write=False)
    roles, levels = role_names(actor), confidentiality_by_doc(db, deal_id)
    query = select(FieldCandidate).where(
        FieldCandidate.deal_id == deal_id, FieldCandidate.field_key == field_key
    )
    if period_key is not None:
        query = query.where(FieldCandidate.period_key == period_key)
    cands = db.scalars(query.order_by(FieldCandidate.period_key, FieldCandidate.reader)).all()
    shown = [c for c in cands if is_visible(c, levels, roles)]
    return make_envelope(
        {"field_key": field_key, "candidates": [_candidate_json(c) for c in shown],
         "hidden_by_confidentiality": len(cands) - len(shown)}
    )  # fmt: skip


@router.post("/fields/{field_key}/accept")
def accept_candidate(
    deal_id: str, field_key: str, body: AcceptBody, request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:  # fmt: skip
    actor, deal = writer_and_deal(db, request, deal_id)
    cand = db.get(FieldCandidate, body.candidate_id)
    if (cand is None or cand.deal_id != deal.id or cand.field_key != field_key
            or cand.period_key != body.period_key):  # fmt: skip
        raise AppError("VALIDATION_ERROR", "Candidate does not belong to this field and period")
    if not is_visible(cand, confidentiality_by_doc(db, deal.id), role_names(actor)):
        raise AppError("ROLE_FORBIDDEN", "Source document is above your confidentiality level")
    reason = _clean_reason(body.reason, required=False)
    result = _record(request, db, deal, actor, field_key=field_key, period_key=body.period_key,
                     candidate_id=cand.id, reason=reason, action="EVIDENCE_ACCEPT")  # fmt: skip
    return make_envelope(result)


@router.post("/fields/{field_key}/correct")
def correct_value(
    deal_id: str, field_key: str, body: CorrectBody, request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:  # fmt: skip
    actor, deal = writer_and_deal(db, request, deal_id)
    reason = _clean_reason(body.reason, required=True)
    text = body.value.strip()
    if not PLAIN_DECIMAL.match(text):
        raise AppError("VALIDATION_ERROR", "Value must be a plain decimal number")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:  # pragma: no cover - the pattern already guards this
        raise AppError("VALIDATION_ERROR", "Value must be a plain decimal number") from exc
    source = _corrected_source(db, deal.id, field_key, body.from_candidate_id)
    human = FieldCandidate(
        deal_id=deal.id, field_key=field_key, value_decimal=value, unit_canonical=body.unit,
        period_key=body.period_key, reader=HUMAN_READER, confidence=Decimal("1"),
        validation_status="HUMAN_CORRECTED", created_at=utc_now(), **source,
    )  # fmt: skip
    db.add(human)
    db.flush()
    result = _record(request, db, deal, actor, field_key=field_key, period_key=body.period_key,
                     candidate_id=human.id, reason=reason, action="EVIDENCE_CORRECT")  # fmt: skip
    return make_envelope(result)


@router.post("/fields/{field_key}/not-available")
def mark_not_available(
    deal_id: str, field_key: str, body: NotAvailableBody, request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:  # fmt: skip
    actor, deal = writer_and_deal(db, request, deal_id)
    reason = _clean_reason(body.reason, required=True)
    result = _record(request, db, deal, actor, field_key=field_key, period_key=body.period_key,
                     candidate_id=None, reason=reason, action="EVIDENCE_NOT_AVAILABLE")  # fmt: skip
    return make_envelope(result)
