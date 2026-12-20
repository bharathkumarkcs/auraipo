"""Seeded users, role-switch identity, and Annex E.4 permission matrix."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from enum import StrEnum
from typing import Annotated, Any

from fastapi import Depends, Header, Request
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db import get_db
from app.errors import AppError
from app.models.base import utc_now
from app.models.review import User


class Role(StrEnum):
    MAKER = "MAKER"
    CHECKER = "CHECKER"
    APPROVER = "APPROVER"
    REVIEWER = "REVIEWER"
    POLICY_OWNER = "POLICY_OWNER"
    ADMIN = "ADMIN"
    AUDITOR = "AUDITOR"
    AI = "AI"


class Action(StrEnum):
    CREATE_DEAL_OR_UPLOAD = "CREATE_DEAL_OR_UPLOAD"
    RUN_PIPELINE = "RUN_PIPELINE"
    WRITE_CANDIDATES = "WRITE_CANDIDATES"
    ACCEPT_OR_CORRECT_VALUE = "ACCEPT_OR_CORRECT_VALUE"
    RESOLVE_CONFLICT = "RESOLVE_CONFLICT"
    DRAFT_NOTE_SECTIONS = "DRAFT_NOTE_SECTIONS"
    SUBMIT_MAKER = "SUBMIT_MAKER"
    SIGN_CHECKER = "SIGN_CHECKER"
    APPROVE_IC_READY = "APPROVE_IC_READY"
    APPROVE_POLICY_PACK = "APPROVE_POLICY_PACK"
    CHANGE_CONFIG_OR_KEYS = "CHANGE_CONFIG_OR_KEYS"
    READ_AUDIT_REPLAY_EXPORT = "READ_AUDIT_REPLAY_EXPORT"


PERMISSION_MATRIX: dict[Action, frozenset[Role]] = {
    Action.CREATE_DEAL_OR_UPLOAD: frozenset({Role.MAKER, Role.CHECKER, Role.ADMIN}),
    Action.RUN_PIPELINE: frozenset({Role.MAKER, Role.CHECKER, Role.ADMIN, Role.AI}),
    Action.WRITE_CANDIDATES: frozenset({Role.MAKER, Role.CHECKER, Role.AI}),
    Action.ACCEPT_OR_CORRECT_VALUE: frozenset({Role.MAKER, Role.CHECKER}),
    Action.RESOLVE_CONFLICT: frozenset({Role.MAKER, Role.CHECKER}),
    Action.DRAFT_NOTE_SECTIONS: frozenset({Role.MAKER, Role.CHECKER, Role.AI}),
    Action.SUBMIT_MAKER: frozenset({Role.MAKER}),
    Action.SIGN_CHECKER: frozenset({Role.CHECKER}),
    Action.APPROVE_IC_READY: frozenset({Role.APPROVER}),
    Action.APPROVE_POLICY_PACK: frozenset({Role.POLICY_OWNER}),
    Action.CHANGE_CONFIG_OR_KEYS: frozenset({Role.ADMIN}),
    Action.READ_AUDIT_REPLAY_EXPORT: frozenset(
        {
            Role.MAKER,
            Role.CHECKER,
            Role.APPROVER,
            Role.REVIEWER,
            Role.POLICY_OWNER,
            Role.ADMIN,
            Role.AUDITOR,
        }
    ),
}

CONFIDENTIALITY_MIN_ROLES: dict[str, frozenset[Role]] = {
    "PUBLIC": frozenset(Role),
    "INTERNAL": frozenset(
        {
            Role.MAKER,
            Role.CHECKER,
            Role.APPROVER,
            Role.REVIEWER,
            Role.POLICY_OWNER,
            Role.ADMIN,
            Role.AUDITOR,
        }
    ),
    "CONFIDENTIAL": frozenset(
        {Role.CHECKER, Role.APPROVER, Role.POLICY_OWNER, Role.ADMIN, Role.AUDITOR}
    ),
}

SEEDED_USERS: tuple[tuple[str, str, list[str]], ...] = (
    ("u-maker", "DCM Analyst (Maker)", [Role.MAKER.value]),
    ("u-checker", "Head of DCM (Checker)", [Role.CHECKER.value]),
    ("u-approver", "IC Approver", [Role.APPROVER.value]),
    ("u-reviewer", "Risk & Compliance Reviewer", [Role.REVIEWER.value]),
    ("u-policy", "Policy Owner", [Role.POLICY_OWNER.value]),
    ("u-admin", "Platform Admin", [Role.ADMIN.value]),
    ("u-auditor", "Concurrent Auditor", [Role.AUDITOR.value]),
    ("u-dual", "Senior DCM (Maker/Checker)", [Role.MAKER.value, Role.CHECKER.value]),
    ("u-ai", "AI System Actor", [Role.AI.value]),
)

# Open desk mode: no sign-in. Each browser without a session becomes a new guest user with a private
# workspace: a guest sees and changes only the deals it created, whatever roles it holds. Guests get
# the human working roles, never AI, ADMIN or POLICY_OWNER (those change settings shared by all).
# Off unless AURA_OPEN_DESK is set.
GUEST_PREFIX = "guest-"
GUEST_DISPLAY_NAME = "Guest analyst"
GUEST_ROLES: tuple[str, ...] = (
    Role.MAKER.value,
    Role.CHECKER.value,
    Role.APPROVER.value,
    Role.REVIEWER.value,
    Role.AUDITOR.value,
)


def is_open_desk_enabled() -> bool:
    """True when AURA_OPEN_DESK switches sign-in off and gives each visitor a private workspace."""
    return os.getenv("AURA_OPEN_DESK", "").strip().lower() in {"true", "1", "yes", "on"}


def is_guest_id(user_id: str | None) -> bool:
    """A guest (private workspace) user: sees only its own deals."""
    return bool(user_id) and str(user_id).startswith(GUEST_PREFIX)


def create_guest_user(session_factory: sessionmaker[Session]) -> User:
    """Create and store a new guest user with a random id."""
    import secrets

    user = User(
        id=f"{GUEST_PREFIX}{secrets.token_hex(12)}",
        display_name=GUEST_DISPLAY_NAME,
        role_set=list(GUEST_ROLES),
        active=True,
        password_hash=None,
    )
    with session_factory() as db:
        db.add(user)
        db.commit()
        db.refresh(user)
        db.expunge(user)
    return user


def seed_users(session_factory: sessionmaker[Session]) -> None:
    """Idempotently populate the seeded demo users in the users table."""
    from app.security.auth import hash_password

    demo_pw = os.getenv("AURA_DEMO_PASSWORD", "").strip()
    demo_hash = hash_password(demo_pw) if demo_pw else None
    with session_factory() as session:
        existing = {row.id: row for row in session.scalars(select(User)).all()}
        changed = False
        now = utc_now()
        for uid, display_name, role_set in SEEDED_USERS:
            is_ai = Role.AI.value in role_set
            target_hash = None if is_ai else demo_hash
            user = existing.get(uid)
            if user is None:
                session.add(
                    User(
                        id=uid,
                        display_name=display_name,
                        role_set=role_set,
                        active=True,
                        password_hash=target_hash,
                        created_at=now,
                    )
                )
                changed = True
            elif not is_ai and user.password_hash is None and target_hash is not None:
                user.password_hash = target_hash
                changed = True
        if changed:
            session.commit()


def check_permission(user_roles: Sequence[str], action: Action) -> None:
    """Enforce Annex E.4 role permissions; raise AI_ACTOR_FORBIDDEN or ROLE_FORBIDDEN."""
    allowed = PERMISSION_MATRIX[action]
    parsed: set[Role] = set()
    for r in user_roles:
        try:
            parsed.add(Role(r))
        except ValueError:
            continue

    if Role.AI in parsed and Role.AI not in allowed:
        raise AppError(
            "AI_ACTOR_FORBIDDEN",
            f"AI actor is not permitted to perform {action.value}",
        )

    if parsed & allowed:
        return

    raise AppError(
        "ROLE_FORBIDDEN",
        f"Roles {list(user_roles)} are not permitted to perform {action.value}",
    )


def ensure_distinct_actor(*, acting_user_id: str, prior_user_id: str, context: str) -> None:
    """Enforce maker != checker and policy author != approver (BR-07)."""
    if acting_user_id == prior_user_id:
        raise AppError(
            "SELF_APPROVAL",
            f"Self-approval is forbidden for {context}: user {acting_user_id}",
        )


def can_view_confidentiality(user_roles: Sequence[str], level: str) -> bool:
    """Check whether any of user's roles may view a given confidentiality level."""
    allowed = CONFIDENTIALITY_MIN_ROLES.get(level.upper(), frozenset())
    parsed: set[Role] = set()
    for r in user_roles:
        try:
            parsed.add(Role(r))
        except ValueError:
            continue
    if Role.AI in parsed and Role.AI not in allowed:
        return False
    return bool(parsed & allowed)


def require_confidentiality(
    user_roles: Sequence[str],
    level: str,
    *,
    context: str = "",
) -> None:
    """Enforce FR-RV-06 confidentiality access; fail closed on unknown levels or AI."""
    normalized = level.strip().upper()
    allowed = CONFIDENTIALITY_MIN_ROLES.get(normalized, frozenset())
    parsed: set[Role] = set()
    for r in user_roles:
        try:
            parsed.add(Role(r))
        except ValueError:
            continue

    if Role.AI in parsed and Role.AI not in allowed:
        raise AppError(
            "AI_ACTOR_FORBIDDEN",
            f"AI actor cannot access {normalized or 'UNKNOWN'} resource",
            ref=context,
        )
    if parsed & allowed:
        return
    raise AppError(
        "ROLE_FORBIDDEN",
        f"Roles {list(user_roles)} cannot access {normalized or 'UNKNOWN'} resource",
        ref=context,
    )


def filter_by_confidentiality[T](
    user_roles: Sequence[str],
    items: Sequence[T],
    get_level: Callable[[T], str],
) -> list[T]:
    """Filter items to only those whose confidentiality level the roles may view."""
    return [item for item in items if can_view_confidentiality(user_roles, get_level(item))]


def resolve_acting_user(db: Session, user_id: str | None) -> User:
    """Look up active user from X-Acting-User header."""
    if not user_id:
        raise AppError("ROLE_FORBIDDEN", "Missing X-Acting-User header")
    user = db.get(User, user_id)
    if user is None or not user.active:
        raise AppError("ROLE_FORBIDDEN", f"Unknown or inactive user: {user_id}")
    return user


def is_acting_user_header_allowed(request: Request) -> bool:
    """Return True when X-Acting-User fallback is enabled via ConfigRegistry or env."""
    registry = getattr(request.app.state, "config_registry", None)
    if registry is not None:
        return bool(registry.get("ALLOW_ACTING_USER_HEADER"))
    return os.getenv("ALLOW_ACTING_USER_HEADER", "").strip().lower() in {
        "true",
        "1",
        "yes",
        "on",
    }


def require_action(action: Action) -> Callable[..., User]:
    """FastAPI dependency enforcing authenticated session or allowed header for the action."""

    def _dep(
        request: Request,
        db: Annotated[Session, Depends(get_db)],
        x_acting_user: str | None = Header(default=None, alias="X-Acting-User"),
    ) -> User:
        auth_uid = getattr(request.state, "authenticated_user_id", None)
        if isinstance(auth_uid, str) and auth_uid:
            user = resolve_acting_user(db, auth_uid)
        else:
            if not is_acting_user_header_allowed(request):
                raise AppError("AUTH_REQUIRED", "Authentication required", http_status=401)
            user = resolve_acting_user(db, x_acting_user)
        check_permission([str(r) for r in user.role_set], action)
        return user

    return _dep


def user_to_dict(user: User) -> dict[str, Any]:
    return {
        "id": user.id,
        "display_name": user.display_name,
        "role_set": list(user.role_set),
        "active": user.active,
    }


class DbUserDirectory:
    """UserDirectory adapter backed by the `users` database table."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._sf = session_factory

    def roles_for(self, user_id: str) -> list[str] | None:
        with self._sf() as session:
            user = session.get(User, user_id)
            if user is None or not user.active:
                return None
            return [str(r) for r in user.role_set]
