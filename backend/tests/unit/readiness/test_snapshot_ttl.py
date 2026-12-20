"""BR-09: snapshot age is checked against field configuration."""

from datetime import UTC, datetime, timedelta

import pytest
from app.readiness.snapshots import Snapshot, SnapshotTTLConfig, snapshot_status

NOW = datetime(2026, 12, 12, 12, tzinfo=UTC)


def test_price_default_boundary_and_stale() -> None:
    config = SnapshotTTLConfig()
    at_boundary = Snapshot("price", NOW - timedelta(hours=24), "SYNTHETIC")
    assert snapshot_status(at_boundary, NOW, config) == "CURRENT"
    assert snapshot_status(at_boundary, NOW + timedelta(seconds=1), config) == "STALE"


def test_rating_default_and_field_override() -> None:
    config = SnapshotTTLConfig(ttl_hours_by_field={"rating": 72})
    rating = Snapshot("rating", NOW - timedelta(hours=73), "SYNTHETIC")
    assert snapshot_status(rating, NOW, config) == "STALE"
    assert snapshot_status(rating, NOW, SnapshotTTLConfig()) == "CURRENT"


def test_missing_ttl_and_future_timestamp_block() -> None:
    with pytest.raises(ValueError, match="TTL"):
        snapshot_status(Snapshot("unknown", NOW, "SYNTHETIC"), NOW, SnapshotTTLConfig())
    with pytest.raises(ValueError, match="future"):
        snapshot_status(
            Snapshot("price", NOW + timedelta(seconds=1), "SYNTHETIC"),
            NOW,
            SnapshotTTLConfig(),
        )
