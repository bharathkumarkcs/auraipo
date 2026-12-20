"""P7.3 role-switch confidentiality filtering with configurable labels."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from app.review.roles import CONFIDENTIALITY_MIN_ROLES


@dataclass(frozen=True)
class AccessPolicy:
    allowed_roles_by_level: Mapping[str, frozenset[str]] = field(
        default_factory=lambda: {
            level: frozenset(role.value for role in roles)
            for level, roles in CONFIDENTIALITY_MIN_ROLES.items()
        }
    )


@dataclass(frozen=True)
class LabelledItem:
    key: str
    confidentiality: str


def visible_items(
    items: tuple[LabelledItem, ...], user_roles: tuple[str, ...], policy: AccessPolicy
) -> tuple[LabelledItem, ...]:
    return tuple(
        item
        for item in items
        if set(user_roles)
        & policy.allowed_roles_by_level.get(item.confidentiality.upper(), frozenset())
    )
