"""Transactional outbox helpers (Spec Section 8.2)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.models.base import new_uuid, utc_now
from app.models.jobs import OutboxEvent


def enqueue_event(
    session: Session,
    *,
    deal_id: str | None,
    event_type: str,
    handler: str,
    payload: dict[str, Any] | None = None,
) -> OutboxEvent:
    """Enqueue an outbox event inside the caller's database transaction."""
    now = utc_now()
    ev = OutboxEvent(
        id=new_uuid(),
        deal_id=deal_id,
        event_type=event_type,
        handler=handler,
        payload_json=payload or {},
        status="PENDING",
        attempts=0,
        progress_pct=0,
        locked_until=None,
        error_message=None,
        created_at=now,
        updated_at=now,
    )
    session.add(ev)
    return ev


def job_to_dict(ev: OutboxEvent) -> dict[str, Any]:
    """Serialize an OutboxEvent for API and SSE responses."""
    return {
        "job_id": ev.id,
        "deal_id": ev.deal_id,
        "event_type": ev.event_type,
        "handler": ev.handler,
        "status": ev.status,
        "attempts": ev.attempts,
        "progress_pct": ev.progress_pct,
        "error_message": ev.error_message,
        "updated_at": ev.updated_at.isoformat().replace("+00:00", "Z"),
    }
