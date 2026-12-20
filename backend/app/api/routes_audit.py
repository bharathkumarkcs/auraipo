"""Audit trail query and hash-chain verification API routes (Spec Section 8.4, Annex D.15)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.models.review import AuditEvent, User
from app.review.audit_chain import event_to_dict, verify_chain
from app.review.roles import Action, is_guest_id, require_action
from app.vault.access import require_deal

router = APIRouter(prefix="/api/v1/deals", tags=["audit"])

_DealIdPath = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")]


def _guest_owns(db: Session, actor: User, deal_id: str) -> None:
    """A guest (private workspace) reads only the history of its own deals."""
    if is_guest_id(actor.id):
        require_deal(db, actor, deal_id)


@router.get("/{deal_id}/audit")
def list_audit_events(
    deal_id: _DealIdPath,
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
    limit: int = Query(default=50, ge=1, le=200),
    cursor: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    _guest_owns(db, _actor, deal_id)
    rows = db.scalars(
        select(AuditEvent)
        .where(AuditEvent.deal_id == deal_id, AuditEvent.seq > cursor)
        .order_by(AuditEvent.seq.asc())
        .limit(limit)
    ).all()
    next_cursor = rows[-1].seq if rows else None
    return make_envelope(
        {
            "items": [event_to_dict(r) for r in rows],
            "next_cursor": next_cursor,
        }
    )


@router.get("/{deal_id}/audit/verify")
def verify_deal_audit_chain(
    deal_id: _DealIdPath,
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    _guest_owns(db, _actor, deal_id)
    result = verify_chain(db, deal_id)
    status = "OK" if result["valid"] else "ERROR"
    exceptions = (
        []
        if result["valid"]
        else [{"category": "AUDIT", "code": "AUDIT_CHAIN_BROKEN", "ref": deal_id}]
    )
    return make_envelope(result, status=status, exceptions=exceptions)
