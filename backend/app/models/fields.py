"""Field dictionary, candidates, accepted values, and evidence graph ORM models (Spec 7.2)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    MONEY_NUMERIC,
    PCT_NUMERIC,
    UUID_STR,
    Base,
    UTCDateTime,
    new_uuid,
    utc_now,
)


class FieldDef(Base):
    """Field dictionary entry."""

    __tablename__ = "field_defs"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    group: Mapped[str] = mapped_column(String(64), nullable=False)
    data_type: Mapped[str] = mapped_column(String(32), nullable=False)
    allowed_units: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    period_rule: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    basis_options: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    criticality: Mapped[str] = mapped_column(String(32), nullable=False, default="NON_CRITICAL")
    source_priority: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    acceptable_sections: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    synonyms: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    checks: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class FieldCandidate(Base):
    """Write-once extracted field candidate from Reader A, Reader B, or Human."""

    __tablename__ = "field_candidates"
    __table_args__ = (
        Index("ix_field_candidates_deal_key_period", "deal_id", "field_key", "period_key"),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("deals.id", ondelete="RESTRICT"), nullable=False
    )
    field_key: Mapped[str] = mapped_column(String(128), nullable=False)
    value_decimal: Mapped[Decimal | None] = mapped_column(MONEY_NUMERIC, nullable=True)
    value_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    unit_canonical: Mapped[str | None] = mapped_column(String(32), nullable=True)
    display_value: Mapped[str | None] = mapped_column(String(128), nullable=True)
    display_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    scale: Mapped[str | None] = mapped_column(String(32), nullable=True)
    period_key: Mapped[str] = mapped_column(String(32), nullable=False, default="STATIC")
    period_start: Mapped[dt.date | None] = mapped_column(nullable=True)
    period_end: Mapped[dt.date | None] = mapped_column(nullable=True)
    basis: Mapped[str | None] = mapped_column(String(32), nullable=True)
    scope: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source_document_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("documents.id", ondelete="RESTRICT"), nullable=True
    )
    pdf_page_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    printed_page_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    table_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("tables.id", ondelete="RESTRICT"), nullable=True
    )
    cell_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("cells.id", ondelete="RESTRICT"), nullable=True
    )
    bbox: Mapped[list[Any] | None] = mapped_column(JSON, nullable=True)
    reader: Mapped[str] = mapped_column(String(16), nullable=False)
    extractor_version: Mapped[str] = mapped_column(String(32), nullable=False, default="0.1.0")
    model_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    confidence: Mapped[Decimal] = mapped_column(PCT_NUMERIC, nullable=False, default=Decimal("0"))
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class AcceptedValue(Base):
    """Write-once human-accepted or corrected value version."""

    __tablename__ = "accepted_values"
    __table_args__ = (
        UniqueConstraint(
            "deal_id",
            "field_key",
            "period_key",
            "version",
            name="uq_accepted_values_deal_key_period_ver",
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
    candidate_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("field_candidates.id", ondelete="RESTRICT"), nullable=True
    )
    accepted_by: Mapped[str] = mapped_column(String(64), nullable=False)
    accepted_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    supersedes_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("accepted_values.id", ondelete="RESTRICT"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class GraphEdge(Base):
    """Evidence and dependency graph edge (Spec 7.2, 8.3)."""

    __tablename__ = "graph_edges"
    __table_args__ = (
        UniqueConstraint(
            "src_type",
            "src_id",
            "dst_type",
            "dst_id",
            "edge_type",
            name="uq_graph_edges_tuple",
        ),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    src_type: Mapped[str] = mapped_column(String(64), nullable=False)
    src_id: Mapped[str] = mapped_column(UUID_STR, nullable=False)
    dst_type: Mapped[str] = mapped_column(String(64), nullable=False)
    dst_id: Mapped[str] = mapped_column(UUID_STR, nullable=False)
    edge_type: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
