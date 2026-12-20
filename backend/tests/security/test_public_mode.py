"""Tests for P7 server-side PUBLIC_MODE enforcement (Spec FR-PUB-01 to FR-PUB-10)."""

from __future__ import annotations

import datetime as dt
import os
from decimal import Decimal
from pathlib import Path

import pytest
from app.main import create_app
from app.security.public_mode import (
    LEGAL_PLACEHOLDER,
    PUBLIC_NOTICE,
    PublicSpendTracker,
    purge_expired_public_artifacts,
)
from fastapi.testclient import TestClient


@pytest.mark.security
def test_public_mode_blocks_general_writes_and_allows_documented_routes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FR-PUB-01..08: When PUBLIC_MODE=true, general writes return 403 while read/replay work."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'pub.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    monkeypatch.setenv("ALLOW_ACTING_USER_HEADER", "true")
    monkeypatch.setenv("PUBLIC_MODE", "true")
    monkeypatch.setenv("UPLOAD_REQUIRES_CODE", "true")
    monkeypatch.setenv("PUBLIC_UPLOAD_CODES", "SYNTHETIC-INVITE-42")
    monkeypatch.setenv("UPLOADS_PER_IP_PER_DAY", "2")

    app = create_app(init_on_create=True)
    with TestClient(app) as client:
        headers = {"X-Acting-User": "u-maker"}

        # Read routes remain open
        assert client.get("/healthz").status_code == 200
        assert client.get("/api/v1/deals", headers=headers).status_code == 200

        # General write routes blocked
        bad_deal = client.post(
            "/api/v1/deals",
            headers=headers,
            json={
                "name": "SYNTHETIC Deal",
                "issuer": "SYNTHETIC Corp",
                "board": "MAINBOARD",
            },
        )
        assert bad_deal.status_code == 403
        assert bad_deal.json()["exceptions"][0]["code"] == "PUBLIC_MODE_READ_ONLY"

        bad_cfg = client.put(
            "/api/v1/admin/config",
            headers={"X-Acting-User": "u-admin"},
            json={"key": "RATE_LIMIT_PER_MIN", "value": 90, "reason": "SYNTHETIC test"},
        )
        assert bad_cfg.status_code == 403
        assert bad_cfg.json()["exceptions"][0]["code"] == "PUBLIC_MODE_READ_ONLY"

        # Upload path enforces invite code and per-IP quota when not session-authenticated
        no_code = client.post("/api/v1/deals/synthetic-deal/documents")
        assert no_code.status_code == 403
        assert no_code.json()["exceptions"][0]["code"] == "UPLOAD_CODE_REQUIRED"

        # With valid upload code, quota consumes cleanly and blocks 3rd upload with 429
        for _ in range(2):
            r = client.post(
                "/api/v1/deals/synthetic-deal/documents",
                headers={
                    "X-Upload-Code": "SYNTHETIC-INVITE-42",
                    "X-Acting-User": "u-maker",
                },
            )
            assert r.status_code != 403

        over_quota = client.post(
            "/api/v1/deals/synthetic-deal/documents",
            headers={
                "X-Upload-Code": "SYNTHETIC-INVITE-42",
                "X-Acting-User": "u-maker",
            },
        )
        assert over_quota.status_code == 429
        assert over_quota.json()["exceptions"][0]["code"] == "RATE_LIMITED"


@pytest.mark.security
def test_public_spend_cap_and_retention_purge(tmp_path: Path) -> None:
    """FR-PUB-03 & FR-PUB-05: Spend cap alerts at 80% / falls back at 100% and retention purges."""
    tracker = PublicSpendTracker()
    first = tracker.record_spend(
        Decimal("8.00"),
        daily_budget_usd=Decimal("10.00"),
        today=dt.date(2026, 12, 1),
    )
    assert first["warning_80pct"] is True
    assert first["exceeded"] is False
    assert first["fallback_mode"] == "cloud"

    second = tracker.record_spend(
        Decimal("2.50"),
        daily_budget_usd=Decimal("10.00"),
        today=dt.date(2026, 12, 1),
    )
    assert second["exceeded"] is True
    assert second["fallback_mode"] == "local"
    assert second["spent_usd"] == "10.50"

    staging = tmp_path / "public_staging"
    staging.mkdir()
    old_file = staging / "expired.pdf"
    new_file = staging / "fresh.pdf"
    old_file.write_bytes(b"%PDF-1.4\n")
    new_file.write_bytes(b"%PDF-1.4\n")

    now = dt.datetime(2026, 12, 15, tzinfo=dt.UTC)
    old_ts = (now - dt.timedelta(days=10)).timestamp()
    new_ts = (now - dt.timedelta(days=1)).timestamp()
    os.utime(old_file, (old_ts, old_ts))
    os.utime(new_file, (new_ts, new_ts))

    res = purge_expired_public_artifacts(staging, retention_days=7, now=now)
    assert res["deleted_count"] == 1
    assert not old_file.exists()
    assert new_file.exists()
    assert PUBLIC_NOTICE == "Decision support only. Not investment advice."
    assert LEGAL_PLACEHOLDER == "TO BE WRITTEN BY LEGAL"
