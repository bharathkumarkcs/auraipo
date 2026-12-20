"""Module tests for P1.7 transactional outbox, worker, sweeper, and SSE (T-NFR)."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.mark.module
def test_t_nfr_outbox_crash_resume_and_idempotent_handler(tmp_path: Path) -> None:
    """T-NFR: Stuck PROCESSING jobs are swept back to PENDING and executed at most once."""
    from app.db import create_session_factory, init_db
    from app.jobs import enqueue_event
    from app.models.jobs import OutboxEvent
    from app.worker import OutboxWorker

    sf = create_session_factory(f"sqlite:///{tmp_path / 'jobs.db'}")
    init_db(sf)

    calls: list[str] = []

    def _handler(payload: dict[str, object]) -> dict[str, object]:
        calls.append(str(payload["doc_id"]))
        return {"ok": True}

    worker = OutboxWorker(sf)
    worker.register("parse_doc", _handler)

    with sf() as session:
        ev = enqueue_event(
            session,
            deal_id="deal-1",
            event_type="document.registered",
            handler="parse_doc",
            payload={"doc_id": "doc-42"},
        )
        # Simulate worker crash mid-flight with expired lease
        ev.status = "PROCESSING"
        ev.locked_until = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=5)
        session.commit()
        ev_id = ev.id

    # Before sweep, worker finds nothing to claim
    assert worker.run_once() == 0
    assert calls == []

    # Sweeper reclaims stuck job
    reclaimed = worker.sweep_stuck()
    assert reclaimed == 1

    # Worker executes it
    processed = worker.run_once()
    assert processed == 1
    assert calls == ["doc-42"]

    # Even if status were manually reset to PENDING, JobExecution prevents duplicate execution
    with sf() as session:
        row = session.get(OutboxEvent, ev_id)
        assert row is not None
        assert row.status == "DONE"
        row.status = "PENDING"
        session.commit()

    worker.run_once()
    assert calls == ["doc-42"]


@pytest.mark.contract
def test_jobs_sse_progress_stream(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """P1.7: GET /api/v1/jobs/{job_id}/stream emits SSE progress event."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'sse.db'}")
    from app.jobs import enqueue_event
    from app.main import create_app

    app = create_app(init_on_create=True)
    with app.state.session_factory() as session:
        ev = enqueue_event(
            session,
            deal_id="deal-sse",
            event_type="pages.ready",
            handler="noop",
            payload={},
        )
        ev.status = "DONE"
        ev.progress_pct = 100
        session.commit()
        job_id = ev.id

    client = TestClient(app)
    r = client.get(f"/api/v1/jobs/{job_id}/stream", headers={"X-Acting-User": "u-maker"})
    assert r.status_code == 200
    assert "text/event-stream" in r.headers["content-type"]
    assert '"progress_pct":100' in r.text or '"progress_pct": 100' in r.text
    assert '"status":"DONE"' in r.text or '"status": "DONE"' in r.text
