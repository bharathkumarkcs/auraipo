"""Transactional audit writes for workflow and exception updates."""

import hashlib
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.models.base import new_uuid, utc_now
from app.models.review import AuditEvent
from app.review.audit_chain import compute_event_hash, genesis_hash


def lock_deal_write(db: Session, deal_id: str) -> None:
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        db.execute(text("BEGIN IMMEDIATE"))
    elif dialect == "postgresql":
        key = int.from_bytes(hashlib.sha256(deal_id.encode()).digest()[:8], "big")
        db.execute(
            text("SELECT pg_advisory_xact_lock(:key)"),
            {"key": key & 0x7FFFFFFFFFFFFFFF},
        )


def add_locked_event(
    db: Session,
    *,
    deal_id: str,
    actor_id: str,
    action: str,
    ref_type: str,
    ref_id: str,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str = "",
) -> AuditEvent:
    latest = db.scalar(
        select(AuditEvent)
        .where(AuditEvent.deal_id == deal_id)
        .order_by(AuditEvent.seq.desc())
        .limit(1)
    )
    event = AuditEvent(
        id=new_uuid(),
        deal_id=deal_id,
        actor_id=actor_id,
        actor_kind="USER",
        action=action,
        ref_type=ref_type,
        ref_id=ref_id,
        before_json=before,
        after_json=after,
        reason=reason,
        seq=1 if latest is None else latest.seq + 1,
        created_at=utc_now(),
        prev_hash=latest.hash if latest is not None else genesis_hash(deal_id),
    )
    event.hash = compute_event_hash(event.prev_hash, event)
    db.add(event)
    return event
