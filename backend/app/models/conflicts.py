"""Conflict court ORM models (Spec Section 7.2, Annex F)."""

from __future__ import annotations

import datetime as dt

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import UUID_STR, Base, UTCDateTime, new_uuid, utc_now


class Conflict(Base):
    """Material disagreement across sources or readers."""

    __tablename__ = "conflicts"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    field_key: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    detected_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class ConflictMember(Base):
    """Candidate participating in a conflict with its source ladder rank."""

    __tablename__ = "conflict_members"

    conflict_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("conflicts.id", ondelete="RESTRICT"), primary_key=True
    )
    candidate_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("field_candidates.id", ondelete="RESTRICT"),
        primary_key=True,
    )
    ladder_rank: Mapped[int] = mapped_column(Integer, nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class ConflictDecision(Base):
    """Write-once human conflict decision requiring a mandatory reason."""

    __tablename__ = "conflict_decisions"
    __table_args__ = (
        CheckConstraint("length(reason) >= 10", name="ck_conflict_decisions_reason_len"),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    conflict_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("conflicts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    chosen_candidate_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("field_candidates.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    decided_by: Mapped[str] = mapped_column(String(64), nullable=False)
    decided_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
