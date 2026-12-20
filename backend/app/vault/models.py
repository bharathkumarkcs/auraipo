"""Vault-owned tables (P2.1 on SQLAlchemy). Both are append-only.

`documents` is a write-once P1 table, so two things the vault used to update in place live here:
the history of a document (registered, type_corrected, checksum_verified) and type corrections.
Migration: migrations/versions/0002_vault_history.py.
"""

from __future__ import annotations

import datetime as dt

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import UUID_STR, Base, UTCDateTime, utc_now


class VaultDocumentHistory(Base):
    """One event in the life of a registered document (ordered by `seq`)."""

    __tablename__ = "vault_document_history"
    __table_args__ = (Index("ix_vault_history_doc_seq", "document_id", "seq"),)

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False
    )
    event: Mapped[str] = mapped_column(String(64), nullable=False)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class VaultTypeCorrection(Base):
    """A corrected document type; the latest row per document wins."""

    __tablename__ = "vault_type_corrections"
    __table_args__ = (Index("ix_vault_corrections_doc_seq", "document_id", "seq"),)

    seq: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("documents.id", ondelete="RESTRICT"), nullable=False
    )
    doc_type: Mapped[str] = mapped_column(String(64), nullable=False)
    authority_tier: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
