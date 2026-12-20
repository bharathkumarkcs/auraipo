"""Output note sections, claims, and build artifact ORM models (Spec Section 7.4)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import UUID_STR, Base, UTCDateTime, new_uuid, utc_now


class NoteSection(Base):
    """IC note section structure."""

    __tablename__ = "note_sections"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    order: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DRAFT")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class NoteClaim(Base):
    """Individual claim/sentence inside a note section with citation lineage."""

    __tablename__ = "note_claims"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    section_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("note_sections.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)  # FACT | CALC | AI_DRAFT
    evidence_ids: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    coverage: Mapped[str] = mapped_column(String(16), nullable=False, default="COMPLETE")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class OutputBuild(Base):
    """Write-once exported artifact build (Excel, Word, PDF, Exceptions, Audit)."""

    __tablename__ = "output_builds"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    path: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    built_from_state_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    cross_check_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
