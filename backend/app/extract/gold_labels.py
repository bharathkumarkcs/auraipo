"""Gold labels: a human's reading of one field at one period, versioned and never edited.

A label is evidence for scoring the extractor, not a value used in a deal. A new label for the same
field and period is a new version; the highest version is the current one.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import UUID_STR, Base, UTCDateTime, new_uuid, utc_now

LABEL_STATUSES = ("LABELLED", "UNSURE", "NOT_IN_DOCUMENT")


class GoldLabel(Base):
    __tablename__ = "gold_labels"
    __table_args__ = (
        UniqueConstraint(
            "deal_id", "field_key", "period_key", "version", name="uq_gold_labels_ver"
        ),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    field_key: Mapped[str] = mapped_column(String(128), nullable=False)
    period_key: Mapped[str] = mapped_column(String(32), nullable=False, default="STATIC")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    value_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    bbox: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    labelled_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
