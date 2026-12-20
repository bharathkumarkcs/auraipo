"""Human recorded public snapshots with append-only provenance."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field, HttpUrl
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.models.base import utc_now
from app.models.review import AuditEvent, User
from app.readiness.snapshots import snapshot_stale
from app.review.roles import Action, require_action
from app.workflow.audit import add_locked_event, lock_deal_write
from app.workflow.deal_access import (
    ID_PATTERN,
    require_deal_access,
    require_human_action,
)

router = APIRouter(prefix="/api/v1", tags=["snapshots"])
DealId = Annotated[str, Path(min_length=1, max_length=64, pattern=ID_PATTERN)]
Database = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))]
Writer = Annotated[User, Depends(require_action(Action.CREATE_DEAL_OR_UPLOAD))]


class SnapshotBody(BaseModel):
    source_name: str = Field(min_length=1, max_length=128)
    source_url: HttpUrl
    captured_at: datetime | None = None
    caveat: str = Field(min_length=1, max_length=1000)


def _item(event: AuditEvent, now: datetime) -> dict[str, Any]:
    data = event.after_json or {}
    raw = data.get("captured_at")
    captured = datetime.fromisoformat(raw) if isinstance(raw, str) else None
    stale = snapshot_stale(captured, now)
    return {
        "id": event.id,
        "source_name": data.get("source_name"),
        "source_url": data.get("source_url"),
        "captured_at": raw,
        "caveat": data.get("caveat"),
        "stale": stale,
        "flags": (["TIMESTAMP_MISSING"] if captured is None else ["STALE_INPUT"] if stale else []),
    }


@router.get("/deals/{deal_id}/snapshots")
def list_snapshots(deal_id: DealId, db: Database, actor: Reader) -> dict[str, Any]:
    require_deal_access(db, deal_id, actor)
    rows = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.deal_id == deal_id, AuditEvent.action == "SNAPSHOT_RECORDED")
        .order_by(AuditEvent.seq.desc())
    ).all()
    now = utc_now()
    return make_envelope({"items": [_item(row, now) for row in rows]})


@router.post("/deals/{deal_id}/snapshots", status_code=201)
def record_snapshot(
    deal_id: DealId, body: SnapshotBody, db: Database, actor: Writer
) -> dict[str, Any]:
    require_human_action(actor, Action.CREATE_DEAL_OR_UPLOAD)
    now = utc_now()
    try:
        snapshot_stale(body.captured_at, now)
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", str(exc)) from exc
    lock_deal_write(db, deal_id)
    require_deal_access(db, deal_id, actor)
    data = {
        "source_name": body.source_name.strip(),
        "source_url": str(body.source_url),
        "captured_at": (body.captured_at.isoformat() if body.captured_at is not None else None),
        "caveat": body.caveat.strip(),
    }
    event = add_locked_event(
        db,
        deal_id=deal_id,
        actor_id=actor.id,
        action="SNAPSHOT_RECORDED",
        ref_type="snapshot",
        ref_id=deal_id,
        after=data,
        reason="Snapshot metadata recorded",
    )
    db.commit()
    return make_envelope(_item(event, now))
