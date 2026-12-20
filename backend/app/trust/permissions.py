"""No AI actor can write an accepted value, a verdict or an approval (BR-02, AC-AI-6)."""

from __future__ import annotations

from enum import StrEnum


class ActorKind(StrEnum):
    HUMAN = "human"
    SYSTEM = "system"
    AI = "ai"


class Action(StrEnum):
    READ_EVIDENCE = "read_evidence"
    PROPOSE_CANDIDATE = "propose_candidate"
    DRAFT_TEXT = "draft_text"
    FLAG_FOR_REVIEW = "flag_for_review"
    ACCEPT_VALUE = "accept_value"
    SET_VERDICT = "set_verdict"
    APPROVE = "approve"
    RESOLVE_CONFLICT = "resolve_conflict"
    FILL_RECOMMENDATION = "fill_recommendation"
    EDIT_POLICY = "edit_policy"
    CHANGE_CONFIG = "change_config"


AI_ALLOWED = frozenset(
    {
        Action.READ_EVIDENCE,
        Action.PROPOSE_CANDIDATE,
        Action.DRAFT_TEXT,
        Action.FLAG_FOR_REVIEW,
    }
)


class PermissionDeniedError(Exception):
    """Raised when an AI actor attempts a write it must never perform."""


def authorize(actor: ActorKind, action: Action) -> None:
    """Allow-list for AI actors: anything not listed is denied."""
    if actor is ActorKind.AI and action not in AI_ALLOWED:
        raise PermissionDeniedError(f"AI actor may not {action.value}")
