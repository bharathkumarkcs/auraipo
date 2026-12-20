"""Tests for P13.4 platform monitoring and operator alerts (Spec Annex I.4)."""

from __future__ import annotations

import datetime as dt
import shutil
from pathlib import Path

import pytest
from app.models.deals import Deal
from app.models.jobs import OutboxEvent
from fastapi.testclient import TestClient
from sqlalchemy import text


@pytest.mark.contract
def test_alerts_endpoint_reports_healthy_baseline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """GET /alerts returns OK envelope with zero active alerts on a healthy instance."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'alerts_ok.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    # The real runner disk can be over the 80% threshold (hosted CI images often are), so the
    # healthy baseline uses a fixed, healthy reading instead of the machine's own disk.
    monkeypatch.setattr(shutil, "disk_usage", lambda _p: (1000, 400, 600))
    from app.main import create_app

    with TestClient(create_app(init_on_create=True)) as client:
        resp = client.get("/alerts")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "OK"
    res = body["result"]
    assert res["healthy"] is True
    assert res["active_count"] == 0
    assert res["alerts"] == []
    assert res["checks"]["provider_quota"]["status"] == "not_configured"


@pytest.mark.contract
def test_alerts_detect_failed_stuck_jobs_disk_error_rate_and_tampered_chain(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """P13.4: Alerts fire on failed job, stuck queue, >80% disk, >5% errors, and broken chain."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'alerts_bad.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    from app.main import create_app
    from app.review.audit_chain import append_audit_event

    app = create_app(init_on_create=True)
    old_ts = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=20)
    with app.state.session_factory() as session:
        session.add(
            Deal(
                id="deal-alert-1",
                name="Tonbo",
                issuer="Tonbo Imaging India Limited",
                board="MAINBOARD",
                state="CREATED",
                created_by="u-maker",
            )
        )
        session.add(
            OutboxEvent(
                id="job-failed-1",
                deal_id="deal-alert-1",
                event_type="PARSE_DOC",
                handler="parse_doc",
                payload_json={},
                status="FAILED",
                attempts=3,
                created_at=old_ts,
                updated_at=old_ts,
            )
        )
        session.add(
            OutboxEvent(
                id="job-stuck-1",
                deal_id="deal-alert-1",
                event_type="EXTRACT",
                handler="extract",
                payload_json={},
                status="PENDING",
                attempts=0,
                created_at=old_ts,
                updated_at=old_ts,
            )
        )
        session.commit()

    append_audit_event(
        app.state.session_factory,
        deal_id="deal-alert-1",
        actor_id="u-maker",
        actor_kind="HUMAN",
        action="DEAL_CREATED",
        ref_type="deal",
        ref_id="deal-alert-1",
        reason="create",
    )

    # Tamper audit row directly in SQLite (bypassing triggers via temp disable)
    with app.state.session_factory() as session:
        session.execute(text("DROP TRIGGER IF EXISTS trg_audit_events_no_update"))
        session.execute(
            text("UPDATE audit_events SET reason = 'tampered' WHERE deal_id = 'deal-alert-1'")
        )
        session.commit()

    # Simulate 25 HTTP requests with 5 errors (20% > 5% threshold)
    for idx in range(20):
        app.state.metrics.record_http_request("GET", f"/ok/{idx}", 200, 10)
    for idx in range(5):
        app.state.metrics.record_http_request("GET", f"/err/{idx}", 500, 10)

    # Simulate 85% disk usage without touching C: or needing real full disk
    monkeypatch.setattr(
        shutil,
        "disk_usage",
        lambda _p: (1000, 850, 150),
    )

    with TestClient(app) as client:
        resp = client.get("/alerts")
    assert resp.status_code == 200
    body = resp.json()
    res = body["result"]
    assert res["healthy"] is False
    codes = {a["code"] for a in res["alerts"]}
    assert "JOB_FAILED" in codes
    assert "QUEUE_STUCK" in codes
    assert "DISK_HIGH" in codes
    assert "ERROR_RATE_HIGH" in codes
    assert "AUDIT_CHAIN_BROKEN" in codes
    # Ensure no raw filesystem paths leak in alert payload
    raw_text = resp.text
    assert str(tmp_path) not in raw_text
