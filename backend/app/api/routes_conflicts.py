"""P5.3 human conflict decision route; no automatic resolution."""

from __future__ import annotations

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Path
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.models.base import utc_now
from app.models.conflicts import Conflict, ConflictDecision, ConflictMember
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.review import User
from app.review.roles import Action, require_action
from app.workflow.deal_access import (
    ID_PATTERN,
    record_audit_event,
    require_deal_access,
    require_human_action,
)

router = APIRouter(prefix="/api/v1", tags=["conflicts"])

_ConflictIdPath = Annotated[str, Path(min_length=1, max_length=64, pattern=ID_PATTERN)]


class ConflictDecisionBody(BaseModel):
    chosen_candidate_id: str = Field(min_length=1, max_length=64, pattern=ID_PATTERN)
    reason: str = Field(min_length=10, max_length=2000)
    version: int = Field(default=1, ge=1, le=1_000_000)


@router.get("/deals/{deal_id}/conflicts")
def list_conflicts(
    deal_id: Annotated[str, Path(min_length=1, max_length=64, pattern=ID_PATTERN)],
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    require_deal_access(db, deal_id, actor)
    rows = db.execute(
        select(Conflict, ConflictMember.candidate_id)
        .outerjoin(ConflictMember, ConflictMember.conflict_id == Conflict.id)
        .where(Conflict.deal_id == deal_id)
        .order_by(
            Conflict.detected_at,
            Conflict.id,
            ConflictMember.ladder_rank,
            ConflictMember.candidate_id,
        )
    )
    items: dict[str, dict[str, Any]] = {}
    for conflict, candidate_id in rows:
        item = items.setdefault(
            conflict.id,
            {
                "id": conflict.id,
                "field_key": conflict.field_key,
                "kind": conflict.kind,
                "status": conflict.status,
                "candidate_ids": [],
            },
        )
        if candidate_id is not None:
            item["candidate_ids"].append(candidate_id)
    return make_envelope({"items": list(items.values())})


@router.post("/conflicts/{conflict_id}/decision")
def decide_conflict(
    conflict_id: _ConflictIdPath,
    body: ConflictDecisionBody,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.RESOLVE_CONFLICT))],
) -> dict[str, Any]:
    require_human_action(actor, Action.RESOLVE_CONFLICT)
    trimmed_reason = body.reason.strip()
    if len(trimmed_reason) < 10:
        raise AppError("REASON_REQUIRED", "Conflict decision reason needs at least 10 characters")

    conflict = db.get(Conflict, conflict_id)
    if conflict is None:
        raise AppError("NOT_FOUND", "Conflict not found", ref=conflict_id)

    members = db.scalars(
        select(ConflictMember).where(ConflictMember.conflict_id == conflict_id)
    ).all()
    candidate_ids = [member.candidate_id for member in members]
    doc_ids: list[str] = []
    if candidate_ids:
        candidates = db.scalars(
            select(FieldCandidate).where(FieldCandidate.id.in_(candidate_ids))
        ).all()
        doc_ids = [c.source_document_id for c in candidates if c.source_document_id]

    require_deal_access(db, conflict.deal_id, actor, doc_ids=doc_ids)

    if conflict.status != "OPEN":
        raise AppError("STATE_INVALID", "Conflict is not open", ref=conflict_id)

    existing_decisions = db.scalar(
        select(func.count())
        .select_from(ConflictDecision)
        .where(ConflictDecision.conflict_id == conflict_id)
    )
    current_version = int(existing_decisions or 0) + 1
    if body.version != current_version:
        raise AppError(
            "STATE_INVALID",
            "Conflict decision version mismatch",
            ref=conflict_id,
            details={
                "expected_version": current_version,
                "provided_version": body.version,
            },
        )

    if body.chosen_candidate_id not in set(candidate_ids):
        raise AppError("VALIDATION_ERROR", "Chosen candidate is not a conflict member")

    res = cast(
        CursorResult[Any],
        db.execute(
            update(Conflict)
            .where(Conflict.id == conflict_id, Conflict.status == "OPEN")
            .values(status="RESOLVED")
        ),
    )
    if res.rowcount != 1:
        db.rollback()
        raise AppError("STATE_INVALID", "Conflict is not open", ref=conflict_id)

    decision = ConflictDecision(
        conflict_id=conflict_id,
        chosen_candidate_id=body.chosen_candidate_id,
        reason=trimmed_reason,
        decided_by=actor.id,
    )
    db.add(decision)
    db.commit()
    db.refresh(decision)

    audit_seq = record_audit_event(
        db,
        deal_id=conflict.deal_id,
        actor_id=actor.id,
        actor_kind="USER",
        action="CONFLICT_RESOLVED",
        ref_type="conflict",
        ref_id=conflict_id,
        before_json={
            "conflict_id": conflict_id,
            "field_key": conflict.field_key,
            "status": "OPEN",
        },
        after_json={
            "conflict_id": conflict_id,
            "decision_id": decision.id,
            "chosen_candidate_id": decision.chosen_candidate_id,
            "retained_candidate_ids": candidate_ids,
            "status": "RESOLVED",
            "version": current_version,
        },
        reason=decision.reason,
    )

    _accept_chosen(db, conflict.deal_id, actor.id, decision.chosen_candidate_id, decision.reason)

    return make_envelope(
        {
            "decision_id": decision.id,
            "conflict_id": conflict_id,
            "chosen_candidate_id": decision.chosen_candidate_id,
            "retained_candidate_ids": candidate_ids,
            "reason": decision.reason,
            "decided_by": actor.id,
            "version": current_version,
            "audit_seq": audit_seq,
        }
    )


def _accept_chosen(
    db: Session, deal_id: str, actor_id: str, candidate_id: str, reason: str
) -> None:
    """The value the person chose becomes the accepted value of its fact and period, so the
    numbers and the note use it: a new accepted version with its own audit event and reason."""
    chosen = db.get(FieldCandidate, candidate_id)
    if chosen is None:
        return
    prior = db.scalars(
        select(AcceptedValue)
        .where(AcceptedValue.deal_id == deal_id, AcceptedValue.field_key == chosen.field_key,
               AcceptedValue.period_key == chosen.period_key)
        .order_by(AcceptedValue.version.desc())
    ).first()  # fmt: skip
    row = AcceptedValue(
        deal_id=deal_id, field_key=chosen.field_key, period_key=chosen.period_key,
        candidate_id=chosen.id, accepted_by=actor_id, accepted_at=utc_now(), reason=reason,
        supersedes_id=None if prior is None else prior.id,
        version=1 if prior is None else prior.version + 1,
    )  # fmt: skip
    db.add(row)
    db.commit()
    record_audit_event(
        db, deal_id=deal_id, actor_id=actor_id, actor_kind="USER", action="EVIDENCE_ACCEPT",
        ref_type="accepted_value", ref_id=row.id,
        before_json=None if prior is None else {"candidate_id": prior.candidate_id,
                                                "version": prior.version},
        after_json={"field_key": chosen.field_key, "period_key": chosen.period_key,
                    "candidate_id": chosen.id, "version": row.version, "from_conflict": True},
        reason=reason,
    )  # fmt: skip
