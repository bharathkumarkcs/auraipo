"""Calculation graph ORM models (Spec Section 7.3)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    MONEY_NUMERIC,
    UUID_STR,
    Base,
    UTCDateTime,
    new_uuid,
    utc_now,
)


class FormulaDef(Base):
    """Versioned formula registry definition."""

    __tablename__ = "formula_defs"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    key: Mapped[str] = mapped_column(String(64), nullable=False)
    expression: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    unit_out: Mapped[str] = mapped_column(String(32), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    guards: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class MetricRun(Base):
    """Write-once Decimal formula execution record."""

    __tablename__ = "metric_runs"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    formula_key: Mapped[str] = mapped_column(String(64), nullable=False)
    formula_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    result_decimal: Mapped[Decimal | None] = mapped_column(MONEY_NUMERIC, nullable=True)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    period: Mapped[str] = mapped_column(String(32), nullable=False, default="STATIC")
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    exception_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    engine_version: Mapped[str] = mapped_column(String(32), nullable=False)
    executed_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class MetricInput(Base):
    """Operand lineage for a metric run."""

    __tablename__ = "metric_inputs"

    metric_run_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("metric_runs.id", ondelete="RESTRICT"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(64), primary_key=True)
    accepted_value_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("accepted_values.id", ondelete="RESTRICT"), nullable=True
    )
    prior_metric_run_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("metric_runs.id", ondelete="RESTRICT"), nullable=True
    )
    value_decimal: Mapped[Decimal | None] = mapped_column(MONEY_NUMERIC, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
