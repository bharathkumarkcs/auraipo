"""Deal exception queue and human resolution."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.models.base import utc_now
from app.models.policy import ExceptionRecord
from app.models.review import User
from app.review.roles import Action, require_action
from app.workflow.audit import add_locked_event, lock_deal_write
from app.workflow.deal_access import (
    ID_PATTERN,
    require_deal_access,
    require_human_action,
)

router = APIRouter(prefix="/api/v1", tags=["exceptions"])
Identifier = Annotated[str, Path(min_length=1, max_length=64, pattern=ID_PATTERN)]
Database = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))]
Resolver = Annotated[User, Depends(require_action(Action.RESOLVE_CONFLICT))]


class ExceptionResolutionBody(BaseModel):
    resolution: str = Field(min_length=1, max_length=1000)
    reason: str = Field(min_length=10, max_length=2000)


def _as_item(item: ExceptionRecord) -> dict[str, str | None]:
    return {
        "id": item.id,
        "category": item.category,
        "severity": item.severity,
        "ref_type": item.ref_type,
        "ref_id": item.ref_id,
        "status": item.status,
        "owner": item.owner,
        "opened_at": item.opened_at.isoformat(),
        "resolved_at": (None if item.resolved_at is None else item.resolved_at.isoformat()),
    }


@router.get("/deals/{deal_id}/exceptions")
def list_exceptions(
    deal_id: Identifier,
    db: Database,
    actor: Reader,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    cursor: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    sort: Literal["opened_at", "-opened_at", "severity"] = "-opened_at",
) -> dict[str, Any]:
    require_deal_access(db, deal_id, actor)
    sort_columns: dict[str, ColumnElement[Any]] = {
        "opened_at": ExceptionRecord.opened_at.asc(),
        "-opened_at": ExceptionRecord.opened_at.desc(),
        "severity": ExceptionRecord.severity.asc(),
    }
    rows = list(
        db.scalars(
            select(ExceptionRecord)
            .where(ExceptionRecord.deal_id == deal_id)
            .order_by(sort_columns[sort], ExceptionRecord.id)
            .offset(cursor)
            .limit(limit + 1)
        )
    )
    return make_envelope(
        {
            "items": [_as_item(row) for row in rows[:limit]],
            "next_cursor": cursor + limit if len(rows) > limit else None,
        }
    )


@router.post("/exceptions/{exception_id}/resolution")
def resolve_exception(
    exception_id: Identifier,
    body: ExceptionResolutionBody,
    db: Database,
    actor: Resolver,
) -> dict[str, Any]:
    require_human_action(actor, Action.RESOLVE_CONFLICT)
    reason, resolution = body.reason.strip(), body.resolution.strip()
    if len(reason) < 10 or not resolution:
        raise AppError(
            "VALIDATION_ERROR",
            "Resolution and a reason of at least 10 characters are required",
        )
    deal_id = db.scalar(select(ExceptionRecord.deal_id).where(ExceptionRecord.id == exception_id))
    if deal_id is None:
        raise AppError("NOT_FOUND", "Exception not found", ref=exception_id)
    lock_deal_write(db, deal_id)
    require_deal_access(db, deal_id, actor)
    item = db.get(ExceptionRecord, exception_id)
    if item is None or item.status != "OPEN":
        raise AppError("STATE_INVALID", "Exception is no longer open", ref=exception_id)
    item.status = "RESOLVED"
    item.resolved_at = utc_now()
    event = add_locked_event(
        db,
        deal_id=deal_id,
        actor_id=actor.id,
        action="EXCEPTION_RESOLVED",
        ref_type="exception",
        ref_id=item.id,
        before={"status": "OPEN"},
        after={"status": item.status, "resolution": resolution},
        reason=reason,
    )
    result = {
        **_as_item(item),
        "resolution": resolution,
        "reason": reason,
        "audit_seq": event.seq,
    }
    db.commit()
    return make_envelope(result)
