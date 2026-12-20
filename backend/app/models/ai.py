"""AI router, failover, verified cache, exemplars, and ML registry ORM models (Spec 7.5)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text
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


class LlmCall(Base):
    """Recorded LLM invocation for metering, audit, and replay."""

    __tablename__ = "llm_calls"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("deals.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    purpose: Mapped[str] = mapped_column(String(64), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(128), nullable=False)
    prompt_key: Mapped[str] = mapped_column(String(64), nullable=False)
    prompt_version: Mapped[str] = mapped_column(String(32), nullable=False)
    temperature: Mapped[Decimal] = mapped_column(PCT_NUMERIC, nullable=False, default=Decimal("0"))
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    tokens_in: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_usd: Mapped[Decimal] = mapped_column(MONEY_NUMERIC, nullable=False, default=Decimal("0"))
    latency_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    switch_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    cache_hit: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class ProviderHealth(Base):
    """Current AI provider failover state."""

    __tablename__ = "provider_health"

    provider: Mapped[str] = mapped_column(String(64), primary_key=True)
    state: Mapped[str] = mapped_column(String(32), nullable=False, default="UP")
    since: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    last_probe_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class FailoverEvent(Base):
    """Write-once AI provider failover transition log."""

    __tablename__ = "failover_events"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    from_model: Mapped[str] = mapped_column(String(128), nullable=False)
    to_model: Mapped[str] = mapped_column(String(128), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    run_context: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class VerifiedCache(Base):
    """Verified AI extraction/draft cache."""

    __tablename__ = "verified_cache"

    input_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    output_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    source_model: Mapped[str] = mapped_column(String(128), nullable=False)
    verified_by: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class Exemplar(Base):
    """Verified extraction exemplar for few-shot grounding."""

    __tablename__ = "exemplars"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    field_key: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    text_context: Mapped[str] = mapped_column(Text, nullable=False)
    value_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    source_candidate_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("field_candidates.id", ondelete="RESTRICT"), nullable=True
    )
    verified_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class MlModel(Base):
    """Classical ML model registry with hold-out gate status."""

    __tablename__ = "ml_models"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    version: Mapped[str] = mapped_column(String(64), primary_key=True)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    gate: Mapped[str] = mapped_column(String(128), nullable=False)
    passed_gate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
