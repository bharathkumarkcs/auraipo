"""Contract and unit tests for P1.9 observability (/healthz, /readyz, /metrics, Annex I.4)."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[3]


def _alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(ROOT / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "backend" / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


@pytest.mark.contract
def test_healthz_is_pure_process_probe(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """GET /healthz returns 200 without lazily initializing the database."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'healthz.db'}")
    from app.main import create_app

    app = create_app()
    client = TestClient(app)
    resp = client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "OK"
    assert body["result"] == {"service": "aura-ipo", "healthy": True}
    assert app.state.db_initialized is False


@pytest.mark.contract
def test_readyz_passes_with_initialized_db_and_writable_artifacts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """GET /readyz returns 200 when DB, schema, and artifact directory are ready."""
    art_dir = tmp_path / "artifacts"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'ready.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(art_dir))
    from app.main import create_app

    with TestClient(create_app()) as client:
        resp = client.get("/readyz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "OK"
    assert body["result"]["ready"] is True
    checks = body["result"]["checks"]
    assert checks["database"]["ok"] is True
    assert checks["migrations"]["ok"] is True
    assert checks["migrations"]["mode"] == "schema_init"
    assert checks["artifacts"]["ok"] is True
    assert art_dir.is_dir()


@pytest.mark.contract
def test_readyz_passes_with_alembic_head_and_fails_when_stale(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """GET /readyz verifies alembic_version matches head and returns 503 if stale."""
    db_url = f"sqlite:///{tmp_path / 'alembic_ready.db'}"
    art_dir = tmp_path / "artifacts"
    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("ARTIFACT_DIR", str(art_dir))
    cfg = _alembic_cfg(db_url)
    command.upgrade(cfg, "head")

    from app.main import create_app

    app = create_app(database_url=db_url, init_on_create=False)
    client = TestClient(app)
    ok_resp = client.get("/readyz")
    assert ok_resp.status_code == 200
    mig = ok_resp.json()["result"]["checks"]["migrations"]
    assert mig["ok"] is True
    assert mig["mode"] == "alembic"
    assert mig["current_revision"] == mig["head_revision"]

    # Simulate stale alembic revision
    with app.state.session_factory() as session:
        session.execute(text("UPDATE alembic_version SET version_num = '0000_stale'"))
        session.commit()

    stale_resp = client.get("/readyz")
    assert stale_resp.status_code == 503
    stale_body = stale_resp.json()
    assert stale_body["status"] == "ERROR"
    assert stale_body["result"]["ready"] is False
    assert stale_body["result"]["checks"]["migrations"]["ok"] is False
    assert stale_body["exceptions"][0]["code"] == "NOT_READY"


@pytest.mark.contract
def test_readyz_returns_503_on_unmigrated_db_bad_artifacts_or_db_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """GET /readyz fails closed (503) if DB uninitialized, unreachable, or artifacts unwritable."""
    art_dir = tmp_path / "artifacts"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'uninit.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(art_dir))
    from app.main import create_app

    # 1) Uninitialized DB (no lifespan, no init_on_create)
    client = TestClient(create_app(init_on_create=False))
    r1 = client.get("/readyz")
    assert r1.status_code == 503
    assert r1.json()["result"]["checks"]["database"]["ok"] is True
    assert r1.json()["result"]["checks"]["migrations"]["ok"] is False

    # 2) Unwritable artifact path (points to an existing file)
    blocking_file = tmp_path / "not_a_dir"
    blocking_file.write_text("file", encoding="utf-8")
    monkeypatch.setenv("ARTIFACT_DIR", str(blocking_file))
    r2 = TestClient(create_app(init_on_create=True)).get("/readyz")
    assert r2.status_code == 503
    assert r2.json()["result"]["checks"]["artifacts"]["ok"] is False

    # 3) Unreachable database path (parent is an existing file)
    monkeypatch.setenv("ARTIFACT_DIR", str(art_dir))
    bad_db_url = f"sqlite:///{blocking_file / 'cannot_open.db'}"
    r3 = TestClient(create_app(database_url=bad_db_url, init_on_create=False)).get("/readyz")
    assert r3.status_code == 503
    assert r3.json()["result"]["checks"]["database"]["ok"] is False


@pytest.mark.contract
def test_metrics_json_and_prometheus_format(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """GET /metrics exposes HTTP, queue, job, OCR, AI, and gate metrics in JSON or Prometheus."""
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'metrics.db'}")
    monkeypatch.setenv("ARTIFACT_DIR", str(tmp_path / "artifacts"))
    from app.jobs import enqueue_event
    from app.main import create_app

    app = create_app(init_on_create=True)
    with app.state.session_factory() as session:
        enqueue_event(
            session,
            deal_id=None,
            event_type="PARSE_DOC",
            handler="parse_doc",
            payload={"doc": "d1"},
        )
        session.commit()

    app.state.metrics.record_job_stage("parse_doc", 250)
    app.state.metrics.record_ocr_pages(12, 3000)
    app.state.metrics.record_ai_call(latency_ms=120, cache_hit=True, failover=False)
    app.state.metrics.record_ai_call(latency_ms=400, cache_hit=False, failover=True)
    app.state.metrics.set_gate_state_counts({"OPEN": 2, "CLOSED": 4})

    client = TestClient(app)
    client.get("/healthz")

    json_resp = client.get("/metrics")
    assert json_resp.status_code == 200
    body = json_resp.json()
    assert body["status"] == "OK"
    res = body["result"]
    assert res["http"]["requests_total"] >= 1
    assert res["queue"]["pending"] == 1
    assert res["queue"]["depth"] == 1
    assert res["jobs"]["by_stage"]["parse_doc"]["duration_ms_sum"] == 250
    assert res["ocr"]["pages_total"] == 12
    assert res["ai"]["calls_total"] == 2
    assert res["ai"]["failovers_total"] == 1
    assert res["ai"]["cache_hit_pct"] == 50
    assert res["gates"]["counts"] == {"CLOSED": 4, "OPEN": 2}

    prom_resp = client.get("/metrics?format=prometheus")
    assert prom_resp.status_code == 200
    assert prom_resp.headers["content-type"].startswith("text/plain")
    text_body = prom_resp.text
    assert "aura_http_requests_total" in text_body
    assert 'aura_queue_depth{status="PENDING"} 1' in text_body
    assert "aura_ocr_pages_total 12" in text_body
    assert "aura_ai_failovers_total 1" in text_body
    assert 'aura_gate_state_count{state="OPEN"} 2' in text_body

    accept_resp = client.get("/metrics", headers={"Accept": "text/plain"})
    assert accept_resp.status_code == 200
    assert "aura_uptime_seconds" in accept_resp.text
