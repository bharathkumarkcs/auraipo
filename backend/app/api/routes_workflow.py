"""Human sign-offs, version history and as-of decision replay."""

from datetime import UTC
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import AwareDatetime, BaseModel, Field
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.api.routes_outputs import _evaluate_deal_readiness
from app.db import get_db
from app.errors import AppError
from app.models.base import new_uuid, utc_now
from app.models.review import AuditEvent, Review, User
from app.review.roles import Action, require_action
from app.workflow.audit import add_locked_event, lock_deal_write
from app.workflow.deal_access import (
    ID_PATTERN,
    load_accepted_facts,
    record_audit_event,
    require_deal_access,
    require_human_action,
)
from app.workflow.history import (
    TRANSITION_EVENT,
    decision_snapshot,
    snapshot_diff,
    state_as_of,
    transitions,
)
from app.workflow.state import DealWorkflow

router = APIRouter(prefix="/api/v1/deals", tags=["workflow"])
DealId = Annotated[str, Path(min_length=1, max_length=64, pattern=ID_PATTERN)]
Database = Annotated[Session, Depends(get_db)]
Reader = Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))]
Version = Annotated[str, Query(pattern=r"^v1\.[0-9]+$", max_length=24)]


class TransitionBody(BaseModel):
    action: Literal["submit_maker", "sign_checker", "approve", "reject"]
    comment: str = Field(default="", max_length=1000)


def _version(event: AuditEvent) -> str:
    return str((event.after_json or {})["version"])


def _snapshot(db: Session, event: AuditEvent) -> dict[str, Any]:
    return {
        "state": (event.after_json or {})["to"],
        **decision_snapshot(db, event.deal_id, event.created_at),
    }


def _permission(action: str, state: str) -> tuple[str, Action]:
    if action == "reject":
        action = "approve" if state == "CHECKER_APPROVED" else "sign_checker"
    return {
        "submit_maker": ("MAKER", Action.SUBMIT_MAKER),
        "sign_checker": ("CHECKER", Action.SIGN_CHECKER),
        "approve": ("APPROVER", Action.APPROVE_IC_READY),
    }[action]


@router.post("/{deal_id}/transition")
def transition_deal(
    deal_id: DealId, body: TransitionBody, db: Database, actor: Reader
) -> dict[str, Any]:
    lock_deal_write(db, deal_id)
    deal = require_deal_access(db, deal_id, actor)
    role, permission = _permission(body.action, deal.state)
    require_human_action(actor, permission)
    events = transitions(db, deal_id)
    last = (events[-1].after_json or {}) if events else {}
    workflow = DealWorkflow(
        deal_id,
        state=deal.state,
        maker_id=last.get("maker_id"),
        checker_id=last.get("checker_id"),
    )
    readiness = _evaluate_deal_readiness(db, deal, load_accepted_facts(db, deal_id))
    ready = set(readiness.open_gates) <= {"MAKER_CHECKER"}
    outcome = workflow.transition(
        body.action,
        role,
        actor.id,
        utc_now(),
        reason=body.comment.strip(),
        preconditions_met=ready or body.action == "reject",
    )
    deal.state = outcome.after
    if body.action == "reject":
        workflow.maker_id = workflow.checker_id = None
    version = f"v1.{len(events)}"
    result = {"from": outcome.before, "to": outcome.after, "version": version}
    db.add(
        Review(
            id=new_uuid(),
            deal_id=deal_id,
            version=len(events) + 1,
            role=role,
            user_id=actor.id,
            decision="REJECTED" if body.action == "reject" else "APPROVED",
            comment=outcome.reason,
        )
    )
    event = add_locked_event(
        db,
        deal_id=deal_id,
        actor_id=actor.id,
        action=TRANSITION_EVENT,
        ref_type="deal",
        ref_id=deal_id,
        before={"state": outcome.before},
        after={
            **result,
            "action": body.action,
            "maker_id": workflow.maker_id,
            "checker_id": workflow.checker_id,
        },
        reason=outcome.reason,
    )
    db.commit()
    return make_envelope({**result, "audit_seq": event.seq})


@router.get("/{deal_id}/versions")
def list_versions(deal_id: DealId, db: Database, actor: Reader) -> dict[str, Any]:
    require_deal_access(db, deal_id, actor)
    return make_envelope(
        {
            "items": [
                {
                    "version": _version(event),
                    "state": (event.after_json or {})["to"],
                    "created_at": event.created_at.isoformat(),
                    "actor_id": event.actor_id,
                    "reason": event.reason,
                    "hash": event.hash,
                }
                for event in transitions(db, deal_id)
            ]
        }
    )


@router.get("/{deal_id}/diff")
def diff_deal_versions(
    deal_id: DealId, a: Version, b: Version, db: Database, actor: Reader
) -> dict[str, Any]:
    require_deal_access(db, deal_id, actor)
    versions = {_version(event): event for event in transitions(db, deal_id)}
    if a not in versions or b not in versions:
        raise AppError("NOT_FOUND", "Deal version not found", ref=deal_id)
    before, after = _snapshot(db, versions[a]), _snapshot(db, versions[b])
    return make_envelope({"a": a, "b": b, "changes": snapshot_diff(before, after)})


@router.post("/{deal_id}/replay")
def replay_deal(
    deal_id: DealId,
    as_of: Annotated[AwareDatetime, Query()],
    db: Database,
    actor: Reader,
) -> dict[str, Any]:
    require_human_action(actor, Action.READ_AUDIT_REPLAY_EXPORT)
    deal = require_deal_access(db, deal_id, actor)
    cutoff = as_of.astimezone(UTC)
    if cutoff < deal.created_at:
        raise AppError("NOT_FOUND", "Deal did not exist at the requested cutoff", ref=deal_id)
    events = transitions(db, deal_id)
    event = next((item for item in reversed(events) if item.created_at <= cutoff), None)
    state = state_as_of(db, deal_id, cutoff)
    snapshot = decision_snapshot(db, deal_id, cutoff)
    seq = record_audit_event(
        db,
        deal_id=deal_id,
        actor_id=actor.id,
        actor_kind="USER",
        action="DEAL_REPLAYED",
        ref_type="deal",
        ref_id=deal_id,
        after_json={"as_of": cutoff.isoformat()},
    )
    return make_envelope(
        {
            "deal_id": deal_id,
            "as_of": cutoff.isoformat(),
            "state": state,
            **snapshot,
            "version": _version(event) if event is not None else None,
            "audit_seq": seq,
        }
    )
