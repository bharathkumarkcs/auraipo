"""Resolve freshness from immutable metric inputs and the current accepted values."""

from collections import defaultdict, deque
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.calc import MetricInput, MetricRun
from app.workflow.deal_access import AcceptedFactRecord


def snapshot_access_state(accessed_at: datetime | None) -> str:
    """A market snapshot without a recorded access time cannot be treated as current."""
    return "MISSING_ACCESS_TIME" if accessed_at is None else "ACCEPTED"


def stale_metric_ids(
    db: Session, deal_id: str, accepted: Sequence[AcceptedFactRecord]
) -> frozenset[str]:
    current = {record.accepted_value_id for record in accepted if record.state == "ACCEPTED"}
    links = db.scalars(
        select(MetricInput)
        .join(MetricRun, MetricRun.id == MetricInput.metric_run_id)
        .where(MetricRun.deal_id == deal_id)
    )
    children: dict[str, set[str]] = defaultdict(set)
    stale: set[str] = set()
    for link in links:
        if link.accepted_value_id is not None and link.accepted_value_id not in current:
            stale.add(link.metric_run_id)
        if link.prior_metric_run_id is not None:
            children[link.prior_metric_run_id].add(link.metric_run_id)
    pending = deque(stale)
    while pending:
        for child in children[pending.popleft()] - stale:
            stale.add(child)
            pending.append(child)
    return frozenset(stale)


def latest_metrics(db: Session, deal_id: str) -> tuple[MetricRun, ...]:
    rows = db.scalars(
        select(MetricRun)
        .where(MetricRun.deal_id == deal_id)
        .order_by(MetricRun.created_at.desc(), MetricRun.id.desc())
    )
    latest: dict[tuple[str, str], MetricRun] = {}
    for run in rows:
        latest.setdefault((run.formula_key, run.period), run)
    return tuple(latest.values())
