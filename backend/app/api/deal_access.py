"""Shared access rules for the evidence and gold-labelling routes.

A deal is visible to its creator and to oversight roles (the AI actor may read, never write); a
write needs a human writer role and the creator or a checker. A deal the user may not use is
NOT_FOUND, so its existence is not revealed. A source document above the user's confidentiality
level hides its candidates.
"""

from __future__ import annotations

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import FieldCandidate
from app.models.review import User
from app.review.roles import (
    Action,
    can_view_confidentiality,
    check_permission,
    is_acting_user_header_allowed,
    is_guest_id,
    resolve_acting_user,
)

OVERSIGHT_ROLES = frozenset({"CHECKER", "APPROVER", "REVIEWER", "AUDITOR", "ADMIN"})


def acting_user(db: Session, request: Request) -> User:
    auth_uid = getattr(request.state, "authenticated_user_id", None)
    if isinstance(auth_uid, str) and auth_uid:
        return resolve_acting_user(db, auth_uid)
    if not is_acting_user_header_allowed(request):
        raise AppError("AUTH_REQUIRED", "Authentication required", http_status=401)
    return resolve_acting_user(db, request.headers.get("X-Acting-User"))


def role_names(actor: User) -> list[str]:
    return [str(role) for role in actor.role_set]


def deal_for(db: Session, deal_id: str, actor: User, *, write: bool) -> Deal:
    """Return the deal if this user may use it; otherwise NOT_FOUND (no existence leak)."""
    deal = db.get(Deal, deal_id)
    roles = set(role_names(actor))
    if deal is not None:
        own = deal.created_by == actor.id
        private = is_guest_id(actor.id)  # a guest's workspace is private, whatever its roles
        elevated = not private and bool(roles & ({"CHECKER"} if write else OVERSIGHT_ROLES))
        ai_reader = not private and not write and "AI" in roles
        if own or elevated or ai_reader:
            return deal
    raise AppError("NOT_FOUND", "Deal not found")


def writer_and_deal(db: Session, request: Request, deal_id: str) -> tuple[User, Deal]:
    actor = acting_user(db, request)
    check_permission(role_names(actor), Action.ACCEPT_OR_CORRECT_VALUE)
    return actor, deal_for(db, deal_id, actor, write=True)


def confidentiality_by_doc(db: Session, deal_id: str) -> dict[str, str]:
    rows = db.execute(
        select(Document.id, Document.confidentiality).where(Document.deal_id == deal_id)
    ).all()
    return {doc_id: level for doc_id, level in rows}


def is_visible(cand: FieldCandidate, levels: dict[str, str], roles: list[str]) -> bool:
    if cand.source_document_id is None:
        return True
    level = levels.get(cand.source_document_id, "CONFIDENTIAL")
    return can_view_confidentiality(roles, level)
