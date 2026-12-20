"""T5 gold-labelling mode (minimal): open a field, see its page and box, save a versioned label.

Human writer roles only (the AI actor and read-only roles are refused), the creator's deals only,
every save is a new version followed by a hash-chained audit event. A label is evidence for
scoring; it never becomes a deal value.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deal_access import (
    confidentiality_by_doc,
    is_visible,
    role_names,
    writer_and_deal,
)
from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.extract.gold_labels import GoldLabel
from app.models.base import utc_now
from app.models.fields import FieldCandidate
from app.review.audit_chain import append_audit_event

router = APIRouter(prefix="/api/v1/deals/{deal_id}/gold", tags=["gold-labelling"])

READER_ORDER = {"HUMAN": 0, "RULE": 1, "A": 2, "B": 3}
MAX_VALUE_CHARS = 500


class LabelBody(BaseModel):
    period_key: str = Field(default="STATIC", min_length=1, max_length=32)
    value: str = Field(default="", max_length=MAX_VALUE_CHARS)
    status: Literal["LABELLED", "UNSURE", "NOT_IN_DOCUMENT"]
    note: str = Field(default="", max_length=2000)


def _latest(db: Session, deal_id: str, field_key: str, period_key: str) -> GoldLabel | None:
    return db.scalars(
        select(GoldLabel)
        .where(
            GoldLabel.deal_id == deal_id,
            GoldLabel.field_key == field_key,
            GoldLabel.period_key == period_key,
        )
        .order_by(GoldLabel.version.desc())
        .limit(1)
    ).first()


def _label_json(row: GoldLabel | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {
        "version": row.version, "value": row.value_text, "status": row.status, "note": row.note,
        "labelled_by": row.labelled_by, "page": row.page, "bbox": row.bbox,
    }  # fmt: skip


def _best_location(
    db: Session, deal_id: str, field_key: str, period_key: str, roles: list[str]
) -> dict[str, Any] | None:
    """Page and box of the first visible candidate that has both (human, rule, then readers)."""
    levels = confidentiality_by_doc(db, deal_id)
    rows = db.scalars(
        select(FieldCandidate).where(
            FieldCandidate.deal_id == deal_id,
            FieldCandidate.field_key == field_key,
            FieldCandidate.period_key == period_key,
        )
    ).all()
    for row in sorted(rows, key=lambda r: READER_ORDER.get(r.reader, 9)):
        if row.pdf_page_index is not None and row.bbox and is_visible(row, levels, roles):
            return {
                "page": row.pdf_page_index, "bbox": row.bbox, "reader": row.reader,
                "source_document_id": row.source_document_id, "candidate_id": row.id,
            }  # fmt: skip
    return None


@router.get("/fields/{field_key}")
def open_field(
    deal_id: str, field_key: str, request: Request, db: Annotated[Session, Depends(get_db)],
    period_key: str = "STATIC",
) -> dict[str, Any]:  # fmt: skip
    actor, deal = writer_and_deal(db, request, deal_id)
    return make_envelope(
        {
            "field_key": field_key, "period_key": period_key,
            "location": _best_location(db, deal.id, field_key, period_key, role_names(actor)),
            "label": _label_json(_latest(db, deal.id, field_key, period_key)),
        }
    )  # fmt: skip


@router.post("/fields/{field_key}/label")
def save_label(
    deal_id: str, field_key: str, body: LabelBody, request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> dict[str, Any]:  # fmt: skip
    actor, deal = writer_and_deal(db, request, deal_id)
    value = body.value.strip()
    if body.status != "NOT_IN_DOCUMENT" and not value:
        raise AppError("VALIDATION_ERROR", "A label needs a value unless it is NOT_IN_DOCUMENT")
    where = _best_location(db, deal.id, field_key, body.period_key, role_names(actor)) or {}
    prior = _latest(db, deal.id, field_key, body.period_key)
    row = GoldLabel(
        deal_id=deal.id, field_key=field_key, period_key=body.period_key,
        version=1 if prior is None else prior.version + 1, value_text=value, status=body.status,
        note=body.note.strip(), page=where.get("page"), bbox=where.get("bbox"),
        labelled_by=actor.id, created_at=utc_now(),
    )  # fmt: skip
    db.add(row)
    db.commit()
    after = {
        "field_key": field_key,
        "period_key": body.period_key,
        **(_label_json(row) or {}),
    }
    append_audit_event(
        request.app.state.session_factory, deal_id=deal.id, actor_id=actor.id, actor_kind="USER",
        action="GOLD_LABEL_SAVE", ref_type="gold_label", ref_id=row.id,
        before_json=_label_json(prior), after_json=after, reason=body.note.strip(),
    )  # fmt: skip
    return make_envelope(after)
