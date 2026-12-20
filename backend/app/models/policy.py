"""Policy, compliance, exposure, and exception ORM models (Spec Section 7.3, Annex F)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    MONEY_NUMERIC,
    UUID_STR,
    Base,
    UTCDateTime,
    new_uuid,
    utc_now,
)


class PolicyPack(Base):
    """Versioned Mainboard or SME investment policy rule pack."""

    __tablename__ = "policy_packs"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    board: Mapped[str] = mapped_column(String(16), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="DRAFT")
    created_by: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class PolicyRule(Base):
    """Individual rule inside a policy pack."""

    __tablename__ = "policy_rules"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    pack_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("policy_packs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    rule_key: Mapped[str] = mapped_column(String(128), nullable=False)
    clause_ref: Mapped[str] = mapped_column(String(128), nullable=False, default="TO_BE_MAPPED")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    input_ref: Mapped[str] = mapped_column(String(128), nullable=False)
    operator: Mapped[str] = mapped_column(String(32), nullable=False)
    threshold: Mapped[Decimal | None] = mapped_column(MONEY_NUMERIC, nullable=True)
    unit: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    on_missing: Mapped[str] = mapped_column(String(32), nullable=False, default="MANUAL_REVIEW")
    on_conflict: Mapped[str] = mapped_column(String(32), nullable=False, default="MANUAL_REVIEW")
    on_stale: Mapped[str] = mapped_column(String(32), nullable=False, default="MANUAL_REVIEW")
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class ComplianceRun(Base):
    """Policy evaluation run on a deal."""

    __tablename__ = "compliance_runs"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    pack_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("policy_packs.id", ondelete="RESTRICT"), nullable=False
    )
    started_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class ComplianceResult(Base):
    """Write-once verdict for one policy rule in a compliance run."""

    __tablename__ = "compliance_results"
    __table_args__ = (
        CheckConstraint(
            "verdict IN ('PASS','FAIL','CONDITIONAL','MANUAL_REVIEW','NOT_YET_TESTABLE')",
            name="ck_compliance_results_verdict",
        ),
    )

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    run_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("compliance_runs.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    rule_id: Mapped[str] = mapped_column(
        UUID_STR, ForeignKey("policy_rules.id", ondelete="RESTRICT"), nullable=False
    )
    actual_decimal: Mapped[Decimal | None] = mapped_column(MONEY_NUMERIC, nullable=True)
    threshold_decimal: Mapped[Decimal | None] = mapped_column(MONEY_NUMERIC, nullable=True)
    verdict: Mapped[str] = mapped_column(String(32), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    reviewer_note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    inputs_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class ExposureSnapshot(Base):
    """Dated CME / issuer / annual exposure summary."""

    __tablename__ = "exposure_snapshots"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    as_on_date: Mapped[dt.date] = mapped_column(nullable=False)
    source_document_id: Mapped[str | None] = mapped_column(
        UUID_STR, ForeignKey("documents.id", ondelete="RESTRICT"), nullable=True
    )
    rows: Mapped[list[Any]] = mapped_column(JSON, nullable=False, default=list)
    ttl_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=24)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)


class ExceptionRecord(Base):
    """Open or resolved exception across the six Spec categories."""

    __tablename__ = "exceptions"

    id: Mapped[str] = mapped_column(UUID_STR, primary_key=True, default=new_uuid)
    deal_id: Mapped[str] = mapped_column(
        UUID_STR,
        ForeignKey("deals.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="HIGH")
    ref_type: Mapped[str] = mapped_column(String(64), nullable=False)
    ref_id: Mapped[str] = mapped_column(UUID_STR, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="OPEN")
    owner: Mapped[str | None] = mapped_column(String(64), nullable=True)
    opened_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
    resolved_at: Mapped[dt.datetime | None] = mapped_column(UTCDateTime, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(UTCDateTime, nullable=False, default=utc_now)
