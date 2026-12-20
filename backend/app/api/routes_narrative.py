"""Narrative blocks of a deal (P8.6): risk factors, litigation, objects, business strengths.

Read only. Any signed-in human role that may read deals, and the AI actor, may read; nobody writes
through this route (blocks are produced by the pipeline and always carry actor AI, status DRAFT_AI,
and the citations a person checks). Deal access and its confidentiality follow `require_deal`.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Path, Query, Request
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.rag.narrative import Topic
from app.rag.narrative_store import NarrativeStore
from app.review.roles import Action, check_permission, resolve_acting_user
from app.vault.access import require_deal

router = APIRouter(prefix="/api/v1", tags=["narrative"])

DealId = Annotated[str, Path(min_length=1, max_length=36, pattern=r"^[A-Za-z0-9_-]+$")]
READ_ACTIONS = (Action.READ_AUDIT_REPLAY_EXPORT, Action.DRAFT_NOTE_SECTIONS)


def narrative_reader(
    db: Annotated[Session, Depends(get_db)],
    x_acting_user: Annotated[str | None, Header(alias="X-Acting-User")] = None,
) -> Any:
    """A human reader or the AI actor. Unknown users and other roles get ROLE_FORBIDDEN."""
    user = resolve_acting_user(db, x_acting_user)
    roles = [str(r) for r in user.role_set]
    for action in READ_ACTIONS:
        try:
            check_permission(roles, action)
            return user
        except AppError:
            continue
    raise AppError("ROLE_FORBIDDEN", "Role may not read narrative blocks")


def _store(request: Request) -> NarrativeStore:
    store = getattr(request.app.state, "narrative_store", None)
    if store is None:
        store = NarrativeStore()
        request.app.state.narrative_store = store
    return store


@router.get("/deals/{deal_id}/narrative")
def get_narrative(
    request: Request,
    deal_id: DealId,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[Any, Depends(narrative_reader)],
    topic: Annotated[str | None, Query(pattern=r"^[a-z_]{1,20}$")] = None,
) -> dict[str, Any]:
    require_deal(db, actor, deal_id)
    if topic is not None and topic not in {t.value for t in Topic}:
        raise AppError("VALIDATION_ERROR", "Unknown narrative topic")
    blocks = _store(request).for_deal(deal_id, topic)
    items = [b.model_dump(mode="json") for b in blocks]
    evidence = [
        {"page_index": c.page_index, "quote": c.quote, "block_id": b.block_id}
        for b in blocks
        for c in b.citations
    ]
    envelope: dict[str, Any] = make_envelope(
        {"deal_id": deal_id, "blocks": items}, evidence=evidence
    )
    return envelope
