"""Deal ORM model (Spec Section 7.1)."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import UUID_STR, Base, UTCDateTime, new_uuid, utc_now


class Deal(Base):
    """Top-level IPO appraisal deal."""

    __tablename__ = "deals"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    issuer: Mapped[str] = mapped_column(String(255), nullable=False)
    board: Mapped[str] = mapped_column(String(16), nullable=False)  # MAINBOARD | SME
    issue_open: Mapped[dt.date | None] = mapped_column(nullable=True)
    issue_close: Mapped[dt.date | None] = mapped_column(nullable=True)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="CREATED")
    policy_pack_id: Mapped[str | None] = mapped_column(UUID_STR, nullable=True)
    template_id: Mapped[str | None] = mapped_column(UUID_STR, nullable=True)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
