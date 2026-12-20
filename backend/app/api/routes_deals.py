"""Deal routes: create, list, get (P2 HTTP). Every read is limited to the user's own deals."""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.models.base import new_uuid, utc_now
from app.models.deals import Deal
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.review import User
from app.review.roles import Action, is_guest_id, require_action
from app.vault.access import audit_user_event, require_deal, sees_all_deals

router = APIRouter(prefix="/api/v1/deals", tags=["deals"])
fields_router = APIRouter(prefix="/api/v1/fields", tags=["fields"])

MAX_PAGE = 100
Text255 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)]
OptionalId = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=36, pattern=r"^[A-Za-z0-9_-]+$"
    ),
]
DealId = Annotated[str, Path(min_length=1, max_length=36, pattern=r"^[A-Za-z0-9_-]+$")]
FieldKey = Annotated[str, Path(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.-]+$")]


class DealCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Text255
    issuer: Text255
    board: Literal["MAINBOARD", "SME"]
    issue_open: dt.date | None = None
    issue_close: dt.date | None = None

    @model_validator(mode="after")
    def _dates_in_order(self) -> DealCreate:
        if self.issue_open and self.issue_close and self.issue_close < self.issue_open:
            raise ValueError("issue_close is before issue_open")
        return self


class DealUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    board: Literal["MAINBOARD", "SME"] | None = None
    policy_pack_id: OptionalId | None = None
    template_id: OptionalId | None = None

    @model_validator(mode="after")
    def _has_changes(self) -> DealUpdate:
        if not self.model_fields_set:
            raise ValueError("at least one field must be provided")
        return self


def deal_to_dict(deal: Deal) -> dict[str, Any]:
    return {
        "deal_id": deal.id,
        "name": deal.name,
        "issuer": deal.issuer,
        "board": deal.board,
        "state": deal.state,
        "policy_pack_id": deal.policy_pack_id,
        "template_id": deal.template_id,
        "issue_open": deal.issue_open.isoformat() if deal.issue_open else None,
        "issue_close": deal.issue_close.isoformat() if deal.issue_close else None,
        "created_by": deal.created_by,
        "created_at": deal.created_at.isoformat().replace("+00:00", "Z"),
    }


@router.post("", status_code=201)
def create_deal(
    request: Request,
    body: DealCreate,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.CREATE_DEAL_OR_UPLOAD))],
) -> JSONResponse:
    deal = Deal(
        id=new_uuid(),
        name=body.name,
        issuer=body.issuer,
        board=body.board,
        issue_open=body.issue_open,
        issue_close=body.issue_close,
        state="CREATED",
        created_by=actor.id,
        created_at=utc_now(),
    )
    db.add(deal)
    db.commit()
    audit_user_event(
        request,
        actor,
        deal_id=deal.id,
        action="deal.create",
        ref_type="deal",
        ref_id=deal.id,
        after={"name": deal.name, "issuer": deal.issuer, "board": deal.board},
    )
    return JSONResponse(status_code=201, content=make_envelope(deal_to_dict(deal)))


@router.get("")
def list_deals(
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> dict[str, Any]:
    query = select(Deal).order_by(Deal.created_at.desc(), Deal.id.asc())
    if is_guest_id(actor.id) or not sees_all_deals([str(r) for r in actor.role_set]):
        query = query.where(Deal.created_by == actor.id)
    rows = db.scalars(query.limit(limit).offset(offset)).all()
    return make_envelope(
        {"items": [deal_to_dict(d) for d in rows], "limit": limit, "offset": offset}
    )


@router.get("/{deal_id}")
def get_deal(
    deal_id: DealId,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    return make_envelope(deal_to_dict(require_deal(db, actor, deal_id)))


@router.patch("/{deal_id}")
def update_deal(
    request: Request,
    deal_id: DealId,
    body: DealUpdate,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.CREATE_DEAL_OR_UPLOAD))],
) -> dict[str, Any]:
    deal = require_deal(db, actor, deal_id)
    before = {
        "board": deal.board,
        "policy_pack_id": deal.policy_pack_id,
        "template_id": deal.template_id,
    }
    if "board" in body.model_fields_set and body.board is not None:
        deal.board = body.board
    if "policy_pack_id" in body.model_fields_set:
        deal.policy_pack_id = body.policy_pack_id
    if "template_id" in body.model_fields_set:
        deal.template_id = body.template_id
    db.commit()
    db.refresh(deal)
    after = {
        "board": deal.board,
        "policy_pack_id": deal.policy_pack_id,
        "template_id": deal.template_id,
    }
    audit_user_event(
        request,
        actor,
        deal_id=deal.id,
        action="deal.update",
        ref_type="deal",
        ref_id=deal.id,
        after={"before": before, "after": after},
    )
    return make_envelope(deal_to_dict(deal))


@fields_router.get("/{key}/lineage")
def get_field_lineage(
    key: FieldKey,
    deal: Annotated[str, Query(min_length=1, max_length=36, pattern=r"^[A-Za-z0-9_-]+$")],
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
    period: Annotated[str | None, Query(min_length=1, max_length=32)] = None,
) -> dict[str, Any]:
    deal_row = require_deal(db, actor, deal)
    stmt = (
        select(AcceptedValue)
        .where(AcceptedValue.deal_id == deal_row.id, AcceptedValue.field_key == key)
        .order_by(AcceptedValue.version.asc(), AcceptedValue.created_at.asc())
    )
    if period is not None:
        stmt = stmt.where(AcceptedValue.period_key == period)
    accepted_rows = db.scalars(stmt).all()
    cand_ids = [row.candidate_id for row in accepted_rows if row.candidate_id]
    cand_map = (
        {
            c.id: c
            for c in db.scalars(select(FieldCandidate).where(FieldCandidate.id.in_(cand_ids))).all()
        }
        if cand_ids
        else {}
    )
    versions: list[dict[str, Any]] = []
    for row in accepted_rows:
        cand = cand_map.get(row.candidate_id) if row.candidate_id else None
        value = None
        if cand is not None:
            value = str(cand.value_decimal) if cand.value_decimal is not None else cand.value_text
        versions.append(
            {
                "accepted_value_id": row.id,
                "version": row.version,
                "period_key": row.period_key,
                "candidate_id": row.candidate_id,
                "supersedes_id": row.supersedes_id,
                "not_available": row.candidate_id is None,
                "value": value,
                "unit": cand.unit_canonical if cand else None,
                "reader": cand.reader if cand else None,
                "source_document_id": cand.source_document_id if cand else None,
                "pdf_page_index": cand.pdf_page_index if cand else None,
                "printed_page_label": cand.printed_page_label if cand else None,
                "table_id": cand.table_id if cand else None,
                "cell_id": cand.cell_id if cand else None,
                "accepted_by": row.accepted_by,
                "accepted_at": row.accepted_at.isoformat().replace("+00:00", "Z"),
                "reason": row.reason,
            }
        )
    return make_envelope(
        {
            "deal_id": deal_row.id,
            "field_key": key,
            "versions": versions,
        }
    )
