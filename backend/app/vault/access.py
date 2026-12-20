"""Who may see which deal and document (routes of P2). No query here returns another deal's data.

Deal rule (ASSUMPTION, no deal-membership table exists yet): a user sees a deal they created, and
users with an oversight role (CHECKER, APPROVER, REVIEWER, POLICY_OWNER, ADMIN, AUDITOR) see every
deal, because the maker-checker-approver flow needs them to. A MAKER sees only own deals. The AI
actor sees nothing through these routes. An unknown or foreign deal answers NOT_FOUND (no oracle).
Document rule: the deal rule plus `can_view_confidentiality` for the document's level.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Final

from fastapi import Request
from sqlalchemy.orm import Session

from app.errors import AppError
from app.models.deals import Deal
from app.models.documents import Document
from app.models.review import User
from app.review.audit_chain import append_audit_event
from app.review.roles import Role, can_view_confidentiality, is_guest_id

OVERSIGHT_ROLES: Final = frozenset(
    {
        Role.CHECKER.value,
        Role.APPROVER.value,
        Role.REVIEWER.value,
        Role.POLICY_OWNER.value,
        Role.ADMIN.value,
        Role.AUDITOR.value,
    }
)


def reject_ai(roles: Sequence[str], what: str) -> None:
    if Role.AI.value in roles:
        raise AppError("AI_ACTOR_FORBIDDEN", f"AI actor may not {what}")


def sees_all_deals(roles: Sequence[str]) -> bool:
    return bool(OVERSIGHT_ROLES & set(roles))


def can_access_deal(user_id: str, roles: Sequence[str], deal: Deal) -> bool:
    if Role.AI.value in roles:
        return False
    if is_guest_id(user_id):
        return deal.created_by == user_id  # a guest's workspace is private, whatever its roles
    return deal.created_by == user_id or sees_all_deals(roles)


def require_deal(db: Session, user: User, deal_id: str) -> Deal:
    deal = db.get(Deal, deal_id)
    roles = [str(r) for r in user.role_set]
    if deal is None or not can_access_deal(user.id, roles, deal):
        raise AppError("NOT_FOUND", "Deal not found")
    return deal


def require_document(db: Session, user: User, doc_id: str) -> tuple[Document, Deal]:
    """The document and its deal, after the deal and confidentiality checks."""
    doc = db.get(Document, doc_id)
    deal = require_deal(db, user, doc.deal_id) if doc is not None else None
    if doc is None or deal is None:
        raise AppError("NOT_FOUND", "Document not found")
    if not can_view_confidentiality([str(r) for r in user.role_set], doc.confidentiality):
        raise AppError("ROLE_FORBIDDEN", "Role may not view this confidentiality level")
    return doc, deal


def audit_user_event(
    request: Request,
    user: User,
    *,
    deal_id: str,
    action: str,
    ref_type: str,
    ref_id: str,
    after: dict[str, Any],
) -> None:
    """Append one hash-chained audit event for a human action (own session, own transaction)."""
    append_audit_event(
        request.app.state.session_factory,
        deal_id=deal_id,
        actor_id=user.id,
        actor_kind="USER",
        action=action,
        ref_type=ref_type,
        ref_id=ref_id,
        after_json=after,
    )
