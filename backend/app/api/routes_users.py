"""Users API route for the demo role switch (Spec Section 17.5)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.models.review import User
from app.review.roles import GUEST_PREFIX, user_to_dict

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.get("")
def list_users(db: Annotated[Session, Depends(get_db)]) -> dict[str, Any]:
    rows = db.scalars(
        select(User)
        .where(User.active.is_(True), User.id.not_like(f"{GUEST_PREFIX}%"))
        .order_by(User.id.asc())
    ).all()
    return make_envelope({"items": [user_to_dict(u) for u in rows]})
