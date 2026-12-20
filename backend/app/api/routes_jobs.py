"""Job status and Server-Sent Events (SSE) progress routes (Spec 5.5, 8.2)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.jobs import job_to_dict
from app.models.jobs import OutboxEvent
from app.models.review import User
from app.review.roles import Action, is_guest_id, require_action
from app.vault.access import require_deal

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

_JobIdPath = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9._-]+$")]


def _guest_may_see(db: Session, actor: User, ev: OutboxEvent) -> bool:
    """A guest (private workspace) sees only jobs of its own deals."""
    if not is_guest_id(actor.id):
        return True
    if not ev.deal_id:
        return False
    try:
        require_deal(db, actor, ev.deal_id)
    except AppError:
        return False
    return True


@router.get("/{job_id}")
def get_job_status(
    job_id: _JobIdPath,
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    ev = db.get(OutboxEvent, job_id)
    if ev is None or not _guest_may_see(db, _actor, ev):
        raise AppError("NOT_FOUND", f"Job not found: {job_id}")
    return make_envelope(job_to_dict(ev))


@router.get("/{job_id}/stream")
async def stream_job_progress(
    job_id: _JobIdPath,
    request: Request,
    _actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> StreamingResponse:
    sf = request.app.state.session_factory
    with sf() as check_db:
        ev0 = check_db.get(OutboxEvent, job_id)
        if ev0 is not None and not _guest_may_see(check_db, _actor, ev0):
            raise AppError("NOT_FOUND", f"Job not found: {job_id}")

    async def _gen() -> AsyncIterator[str]:
        for _ in range(30):
            with sf() as session:
                ev = session.get(OutboxEvent, job_id)
                if ev is None:
                    err = json.dumps({"error": "NOT_FOUND", "job_id": job_id})
                    yield f"event: error\ndata: {err}\n\n"
                    return
                payload = json.dumps(job_to_dict(ev), separators=(",", ":"))
                yield f"event: progress\ndata: {payload}\n\n"
                if ev.status in {"DONE", "FAILED"}:
                    return
            await asyncio.sleep(0.2)

    return StreamingResponse(_gen(), media_type="text/event-stream")
