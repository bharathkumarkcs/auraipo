"""Operator alert evaluator for queue, disk, error rate, and audit chain (Annex I.4)."""

from __future__ import annotations

import datetime as dt
import shutil
from collections.abc import Callable
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_artifact_dir
from app.models.deals import Deal
from app.models.jobs import OutboxEvent
from app.observability.metrics import MetricsRegistry
from app.review.audit_chain import verify_chain


def _ensure_utc(value: dt.datetime) -> dt.datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=dt.UTC)
    return value.astimezone(dt.UTC)


def evaluate_alerts(
    session_factory: sessionmaker[Session],
    metrics: MetricsRegistry,
    *,
    stuck_threshold_seconds: int = 300,
    disk_threshold_pct: int = 80,
    error_rate_threshold_pct: int = 5,
    min_requests_for_error_rate: int = 20,
    provider_status_fn: Callable[[], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Evaluate active operator alerts without leaking paths or secrets."""
    alerts: list[dict[str, Any]] = []
    checks: dict[str, Any] = {}
    now = dt.datetime.now(dt.UTC)
    cutoff = now - dt.timedelta(seconds=stuck_threshold_seconds)

    # 1) Outbox failed & stuck jobs + 2) Audit chain verification per deal
    failed_count = 0
    stuck_count = 0
    broken_deals: list[str] = []
    try:
        with session_factory() as session:
            failed_count = int(
                session.scalar(
                    select(func.count(OutboxEvent.id)).where(OutboxEvent.status == "FAILED")
                )
                or 0
            )
            pending_rows = session.scalars(
                select(OutboxEvent).where(OutboxEvent.status.in_(["PENDING", "PROCESSING"]))
            ).all()
            for row in pending_rows:
                if _ensure_utc(row.updated_at) <= cutoff:
                    stuck_count += 1

            deal_ids = list(session.scalars(select(Deal.id)).all())
            for deal_id in deal_ids:
                res = verify_chain(session, str(deal_id))
                if not res.get("valid", False):
                    broken_deals.append(str(deal_id))
        checks["queue"] = {
            "ok": failed_count == 0 and stuck_count == 0,
            "failed": failed_count,
            "stuck": stuck_count,
        }
        checks["audit_chain"] = {
            "ok": len(broken_deals) == 0,
            "broken_deals": broken_deals,
        }
    except SQLAlchemyError:
        checks["queue"] = {"ok": False, "error": "database unavailable"}
        checks["audit_chain"] = {"ok": False, "error": "database unavailable"}
        alerts.append(
            {
                "code": "DATABASE_UNAVAILABLE",
                "severity": "critical",
                "message": "Database unavailable during alert check",
                "ref": "database",
            }
        )

    if failed_count > 0:
        alerts.append(
            {
                "code": "JOB_FAILED",
                "severity": "high",
                "message": f"{failed_count} outbox job(s) in FAILED state",
                "ref": "outbox_events",
            }
        )
    if stuck_count > 0:
        alerts.append(
            {
                "code": "QUEUE_STUCK",
                "severity": "high",
                "message": f"{stuck_count} outbox job(s) stuck beyond {stuck_threshold_seconds}s",
                "ref": "outbox_events",
            }
        )
    for deal_id in broken_deals:
        alerts.append(
            {
                "code": "AUDIT_CHAIN_BROKEN",
                "severity": "critical",
                "message": "Audit hash chain verification failed",
                "ref": deal_id,
            }
        )

    # 3) Artifact disk usage (never return filesystem paths)
    artifact_dir = get_artifact_dir()
    try:
        artifact_dir.mkdir(parents=True, exist_ok=True)
        total, used, _free = shutil.disk_usage(artifact_dir)
        used_pct = (used * 100) // total if total > 0 else 0
        disk_ok = used_pct < disk_threshold_pct
        checks["disk"] = {
            "ok": disk_ok,
            "used_pct": used_pct,
            "threshold_pct": disk_threshold_pct,
        }
        if not disk_ok:
            alerts.append(
                {
                    "code": "DISK_HIGH",
                    "severity": "high",
                    "message": (
                        f"Artifact volume usage at {used_pct}% (threshold {disk_threshold_pct}%)"
                    ),
                    "ref": "artifacts",
                }
            )
    except OSError:
        checks["disk"] = {"ok": False, "error": "artifact volume unavailable"}
        alerts.append(
            {
                "code": "DISK_UNAVAILABLE",
                "severity": "critical",
                "message": "Artifact volume unavailable",
                "ref": "artifacts",
            }
        )

    # 4) HTTP 5xx error rate
    snap = metrics.snapshot(session_factory)
    req_total = int(snap["http"]["requests_total"])
    err_total = int(snap["http"]["errors_total"])
    err_pct = (err_total * 100) // req_total if req_total > 0 else 0
    err_ok = req_total < min_requests_for_error_rate or err_pct < error_rate_threshold_pct
    checks["error_rate"] = {
        "ok": err_ok,
        "requests_total": req_total,
        "errors_total": err_total,
        "error_pct": err_pct,
        "threshold_pct": error_rate_threshold_pct,
    }
    if not err_ok:
        alerts.append(
            {
                "code": "ERROR_RATE_HIGH",
                "severity": "high",
                "message": f"HTTP 5xx error rate at {err_pct}% ({err_total}/{req_total})",
                "ref": "http",
            }
        )

    # 5) Optional AI provider quota / breaker hook (P8)
    if provider_status_fn is None:
        checks["provider_quota"] = {"status": "not_configured"}
    else:
        p_info = provider_status_fn()
        checks["provider_quota"] = p_info
        if p_info.get("quota_out"):
            alerts.append(
                {
                    "code": "PROVIDER_QUOTA_OUT",
                    "severity": "medium",
                    "message": "AI provider quota exhausted; deterministic fallback active",
                    "ref": "ai_router",
                }
            )
        if p_info.get("breaker_open"):
            alerts.append(
                {
                    "code": "BREAKER_OPEN",
                    "severity": "medium",
                    "message": "AI provider circuit breaker open",
                    "ref": "ai_router",
                }
            )

    return {
        "healthy": len(alerts) == 0,
        "active_count": len(alerts),
        "alerts": alerts,
        "checks": checks,
    }
