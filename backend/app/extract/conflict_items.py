"""Structured detail for a conflict: field, page, both values (sidecar of `conflicts`).

The P1 `conflicts` table keeps kind and status; this sidecar adds what a reviewer needs to see
without opening the candidates: the two pages and the two values in dispute.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import MONEY_NUMERIC, UUID_STR, Base, UTCDateTime, utc_now


class ConflictItemDetail(Base):
    """Page and values behind one conflict raised by an agreement or footing check."""

    __tablename__ = "conflict_item_details"

    conflict_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("conflicts.id", ondelete="RESTRICT"), primary_key=True
    )
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)  # VALUE | FOOTING
    field_key: Mapped[str] = mapped_column(String(128), nullable=False)
    period_key: Mapped[str] = mapped_column(String(32), nullable=False, default="STATIC")
    scope: Mapped[str | None] = mapped_column(String(32), nullable=True)
    page_a: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_b: Mapped[int | None] = mapped_column(Integer, nullable=True)
    value_a: Mapped[Decimal | None] = mapped_column(MONEY_NUMERIC, nullable=True)
    value_b: Mapped[Decimal | None] = mapped_column(MONEY_NUMERIC, nullable=True)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
