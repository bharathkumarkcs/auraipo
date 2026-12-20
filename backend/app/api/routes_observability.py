"""Observability probe and metrics endpoints (/healthz, /readyz, /metrics)."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from alembic.config import Config as AlembicConfig
from alembic.script import ScriptDirectory
from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError

from app.api.envelope import make_envelope
from app.config import get_artifact_dir
from app.observability.alerts import evaluate_alerts
from app.observability.logging import get_request_id
from app.observability.metrics import MetricsRegistry

router = APIRouter(tags=["observability"])

_REQUIRED_CORE_TABLES = {
    "deals",
    "documents",
    "audit_events",
    "outbox_events",
    "config_entries",
    "secrets",
}

_BACKEND_DIR = Path(__file__).resolve().parents[2]


def _expected_alembic_head() -> str | None:
    ini_path = _BACKEND_DIR / "alembic.ini"
    mig_dir = _BACKEND_DIR / "migrations"
    if not ini_path.is_file() or not mig_dir.is_dir():
        return None
    cfg = AlembicConfig(str(ini_path))
    cfg.set_main_option("script_location", str(mig_dir))
    script = ScriptDirectory.from_config(cfg)
    return script.get_current_head()


def _check_database_and_migrations(
    request: Request,
) -> tuple[dict[str, Any], dict[str, Any]]:
    sf = request.app.state.session_factory
    try:
        with sf() as session:
            session.execute(text("SELECT 1"))
            conn = session.connection()
            dialect = conn.dialect.name
            tables = set(inspect(conn).get_table_names())
            db_check: dict[str, Any] = {"ok": True, "dialect": dialect}

            if "alembic_version" in tables:
                rev_row = session.execute(text("SELECT version_num FROM alembic_version")).first()
                current_rev = str(rev_row[0]) if rev_row and rev_row[0] else None
                head_rev = _expected_alembic_head()
                missing = sorted(_REQUIRED_CORE_TABLES - tables)
                ok = (
                    current_rev is not None
                    and (head_rev is None or current_rev == head_rev)
                    and not missing
                )
                mig_check: dict[str, Any] = {
                    "ok": ok,
                    "mode": "alembic",
                    "current_revision": current_rev,
                    "head_revision": head_rev,
                    "missing_tables": missing,
                }
            else:
                missing = sorted(_REQUIRED_CORE_TABLES - tables)
                ok = len(missing) == 0
                mig_check = {
                    "ok": ok,
                    "mode": "schema_init" if ok else "uninitialized",
                    "table_count": len(tables),
                    "missing_tables": missing,
                }
            return db_check, mig_check
    except (SQLAlchemyError, OSError):
        return (
            {"ok": False, "error": "database unavailable"},
            {"ok": False, "mode": "unknown", "error": "database unavailable"},
        )


def _check_artifacts_dir() -> dict[str, Any]:
    artifact_dir = get_artifact_dir()
    try:
        artifact_dir.mkdir(parents=True, exist_ok=True)
        probe = artifact_dir / f".readyz_probe_{uuid.uuid4().hex}"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return {"ok": True}
    except OSError:
        return {"ok": False, "error": "artifact directory unavailable"}


@router.get("/healthz")
def healthz() -> dict[str, Any]:
    """Liveness probe: verifies the API process is responsive without touching DB."""
    return make_envelope(
        {"service": "aura-ipo", "healthy": True},
        run_id=get_request_id(),
    )


@router.get("/readyz", response_model=None)
def readyz(request: Request) -> Response:
    """Readiness probe: checks database, migrations, and writable artifact folder."""
    db_check, mig_check = _check_database_and_migrations(request)
    art_check = _check_artifacts_dir()
    checks = {
        "database": db_check,
        "migrations": mig_check,
        "artifacts": art_check,
    }
    failed = [name for name, item in checks.items() if not item.get("ok")]
    if failed:
        return JSONResponse(
            status_code=503,
            content=make_envelope(
                {"ready": False, "checks": checks},
                status="ERROR",
                exceptions=[
                    {
                        "category": "SYSTEM",
                        "code": "NOT_READY",
                        "ref": ",".join(failed),
                    }
                ],
                run_id=get_request_id(),
            ),
        )
    return JSONResponse(
        status_code=200,
        content=make_envelope(
            {"ready": True, "checks": checks},
            run_id=get_request_id(),
        ),
    )


@router.get("/metrics", response_model=None)
def metrics(
    request: Request,
    fmt: str | None = Query(default=None, alias="format"),
) -> Response:
    """Expose service metrics in Section 8.5 JSON envelope or Prometheus text format."""
    registry: MetricsRegistry = request.app.state.metrics
    sf = request.app.state.session_factory
    accept = request.headers.get("accept", "").lower()
    want_prom = (
        fmt == "prometheus" or "text/plain" in accept or "application/openmetrics-text" in accept
    )
    if want_prom:
        return PlainTextResponse(
            content=registry.render_prometheus(sf),
            media_type="text/plain; version=0.0.4; charset=utf-8",
        )
    return JSONResponse(
        status_code=200,
        content=make_envelope(
            registry.snapshot(sf),
            run_id=get_request_id(),
        ),
    )


@router.get("/alerts")
def alerts(request: Request) -> dict[str, Any]:
    """Evaluate platform operator alerts (queue, disk, error rate, audit chain)."""
    registry: MetricsRegistry = request.app.state.metrics
    sf = request.app.state.session_factory
    provider_fn = getattr(request.app.state, "provider_alert_hook", None)
    return make_envelope(
        evaluate_alerts(sf, registry, provider_status_fn=provider_fn),
        run_id=get_request_id(),
    )
