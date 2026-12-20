"""Outbox jobs, idempotency, and HTTP idempotency ORM models (Spec 8.2, Annex E.1)."""

from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import JSON, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import UUID_STR, Base, UTCDateTime, new_uuid, utc_now


class OutboxEvent(Base):
    """Transactional outbox event for background worker dispatch (Spec 8.2)."""

    __tablename__ = "outbox_events"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str | None] = mapped_column(UUID_STR, nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    handler: Mapped[str] = mapped_column(String(64), nullable=False)
    payload_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PENDING", index=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    progress_pct: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    updated_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class JobExecution(Base):
    """Idempotency ledger per (event_id, handler) (Spec 8.2)."""

    __tablename__ = "job_executions"

    event_id: Mapped[str] = mapped_column(UUID_STR, primary_key=True)
    handler: Mapped[str] = mapped_column(String(64), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="DONE")
    result_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    executed_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class IdempotencyRecord(Base):
    """HTTP POST idempotency cache (Spec Annex E.1)."""

    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint(
            "method",
            "path",
            "idempotency_key",
            name="uq_idempotency_method_path_key",
        ),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    method: Mapped[str] = mapped_column(String(16), nullable=False)
    path: Mapped[str] = mapped_column(String(255), nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    response_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
