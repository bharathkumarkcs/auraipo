"""Pure BR-09 snapshot TTL check; persistence supplies snapshots and configuration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Literal

SnapshotStatus = Literal["CURRENT", "STALE"]


@dataclass(frozen=True)
class SnapshotTTLConfig:
    """TTL configuration key is ``ttl_hours_by_field``; defaults follow BR-09."""

    ttl_hours_by_field: dict[str, int] = field(
        default_factory=lambda: {"price": 24, "rating": 30 * 24}
    )

    def __post_init__(self) -> None:
        if any(
            not isinstance(hours, int) or isinstance(hours, bool) or hours <= 0
            for hours in self.ttl_hours_by_field.values()
        ):
            raise ValueError("TTL hours must be positive integers")


@dataclass(frozen=True)
class Snapshot:
    field_key: str
    retrieved_at: datetime
    source_id: str

    def __post_init__(self) -> None:
        if not self.field_key or not self.source_id or self.retrieved_at.tzinfo is None:
            raise ValueError("Snapshot needs field, source and timezone-aware retrieval time")


def snapshot_status(
    snapshot: Snapshot, as_of: datetime, config: SnapshotTTLConfig
) -> SnapshotStatus:
    if as_of.tzinfo is None:
        raise ValueError("Snapshot check needs timezone-aware as_of")
    hours = config.ttl_hours_by_field.get(snapshot.field_key)
    if hours is None:
        raise ValueError(f"TTL missing for {snapshot.field_key}")
    age = as_of - snapshot.retrieved_at
    if age < timedelta(0):
        raise ValueError("Snapshot retrieval time is in the future")
    return "STALE" if age > timedelta(hours=hours) else "CURRENT"


def snapshot_stale(captured_at: datetime | None, as_of: datetime, ttl_hours: int = 24) -> bool:
    """Unknown access time is stale; known times use the existing default TTL."""
    if captured_at is None:
        return True
    if captured_at.tzinfo is None or as_of.tzinfo is None or captured_at > as_of:
        raise ValueError("Capture time must be timezone aware and cannot be in the future")
    return as_of - captured_at > timedelta(hours=ttl_hours)
