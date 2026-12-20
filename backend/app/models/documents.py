"""Document vault and reading layout ORM models (Spec Section 7.1)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import PCT_NUMERIC, UUID_STR, Base, UTCDateTime, new_uuid, utc_now


class Document(Base):
    """Write-once registered source document or snapshot."""

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint(
            "deal_id",
            "sha256",
            "doc_type",
            "version_label",
            name="uq_documents_deal_sha_type_ver",
        ),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False)
    authority_tier: Mapped[int] = mapped_column(Integer, nullable=False, default=6)
    version_label: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    doc_date: Mapped[dt.date | None] = mapped_column(nullable=True)
    source_owner: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    confidentiality: Mapped[str] = mapped_column(String(32), nullable=False, default="PUBLIC")
    licence_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ingested_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    ocr_status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING")
    storage_path: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Snapshot(Base):
    """Time-stamped external snapshot metadata with TTL."""

    __tablename__ = "snapshots"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False
    )
    source_url_text: Mapped[str] = mapped_column(Text, nullable=False)
    retrieved_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False)
    ttl_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Page(Base):
    """Write-once parsed PDF/image page."""

    __tablename__ = "pages"
    __table_args__ = (Index("ix_pages_doc_page", "document_id", "pdf_page_index"),)

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False
    )
    pdf_page_index: Mapped[int] = mapped_column(Integer, nullable=False)
    printed_page_label: Mapped[str | None] = mapped_column(String(32), nullable=True)
    width: Mapped[Decimal] = mapped_column(PCT_NUMERIC, nullable=False, default=Decimal("0"))
    height: Mapped[Decimal] = mapped_column(PCT_NUMERIC, nullable=False, default=Decimal("0"))
    text_layer_quality: Mapped[Decimal] = mapped_column(
        PCT_NUMERIC, nullable=False, default=Decimal("0")
    )
    ocr_engine: Mapped[str | None] = mapped_column(String(32), nullable=True)
    ocr_mean_conf: Mapped[Decimal | None] = mapped_column(PCT_NUMERIC, nullable=True)
    image_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="OK")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Section(Base):
    """Document chapter / section index."""

    __tablename__ = "sections"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("documents.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    chapter_code: Mapped[str] = mapped_column(String(64), nullable=False)
    start_page: Mapped[int] = mapped_column(Integer, nullable=False)
    end_page: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Block(Base):
    """Write-once layout block on a page."""

    __tablename__ = "blocks"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    page_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("pages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    bbox: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    reading_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    section_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("sections.id", ondelete="RESTRICT"), nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Table(Base):
    """Write-once extracted table."""

    __tablename__ = "tables"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    page_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("pages.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    block_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("blocks.id", ondelete="RESTRICT"), nullable=True
    )
    table_group_id: Mapped[str | None] = mapped_column(UUID_STR, nullable=True)
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    header_rows: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    reader: Mapped[str] = mapped_column(String(8), nullable=False, default="A")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Cell(Base):
    """Write-once extracted table cell."""

    __tablename__ = "cells"
    __table_args__ = (Index("ix_cells_table_row_col", "table_id", "row", "col"),)

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    table_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("tables.id", ondelete="RESTRICT"), nullable=False
    )
    row: Mapped[int] = mapped_column(Integer, nullable=False)
    col: Mapped[int] = mapped_column(Integer, nullable=False)
    row_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    col_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    bbox: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    ocr_conf: Mapped[Decimal | None] = mapped_column(PCT_NUMERIC, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
