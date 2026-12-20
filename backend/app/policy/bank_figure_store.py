"""Find the bank's own figures and the exposure summary among a deal's dated snapshots (ADR-0040).

Bank figures and the exposure summary share the `exposure_snapshots` table. They are told apart
by their rows: `bank.*` rows are bank figures, any other row is exposure data. Each is read from
the newest snapshot that holds its kind, so saving one never hides the other.

A bank figure counts as accepted only when the audit trail holds the matching
`BANK_FIGURES_ENTERED` event for that snapshot, written by an active person, with the same values.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.policy import ExposureSnapshot
from app.models.review import AuditEvent, User
from app.policy.engine import BANK_FIGURE_PREFIX

BANK_FIGURES_ENTERED = "BANK_FIGURES_ENTERED"
SNAPSHOT_REF_TYPE = "exposure_snapshot"


def _rows(snapshot: ExposureSnapshot) -> list[dict[str, Any]]:
    return [row for row in snapshot.rows or [] if isinstance(row, dict)]


def _is_bank_row(row: dict[str, Any]) -> bool:
    key = row.get("key")
    return isinstance(key, str) and key.startswith(BANK_FIGURE_PREFIX)


def has_bank_rows(snapshot: ExposureSnapshot) -> bool:
    return any(_is_bank_row(row) for row in _rows(snapshot))


def has_exposure_rows(snapshot: ExposureSnapshot) -> bool:
    """True when the snapshot carries exposure data, or is an empty dated summary."""
    rows = _rows(snapshot)
    return not rows or any(not _is_bank_row(row) for row in rows)


def bank_rows(snapshot: ExposureSnapshot | None) -> dict[str, dict[str, Any]]:
    if snapshot is None:
        return {}
    return {str(row["key"]): row for row in _rows(snapshot) if _is_bank_row(row)}


def _newest_first(db: Session, deal_id: str) -> Iterator[ExposureSnapshot]:
    yield from db.scalars(
        select(ExposureSnapshot)
        .where(ExposureSnapshot.deal_id == deal_id)
        .order_by(
            ExposureSnapshot.as_on_date.desc(),
            ExposureSnapshot.created_at.desc(),
            ExposureSnapshot.id.desc(),
        )
    )


def latest_bank_figures(db: Session, deal_id: str) -> ExposureSnapshot | None:
    return next((s for s in _newest_first(db, deal_id) if has_bank_rows(s)), None)


def latest_exposure(db: Session, deal_id: str) -> ExposureSnapshot | None:
    return next((s for s in _newest_first(db, deal_id) if has_exposure_rows(s)), None)


def audited_figure_keys(db: Session, snapshot: ExposureSnapshot) -> frozenset[str]:
    """Bank figure keys of this snapshot that an audited, active person entered as stored."""
    event = db.scalar(
        select(AuditEvent)
        .where(
            AuditEvent.deal_id == snapshot.deal_id,
            AuditEvent.action == BANK_FIGURES_ENTERED,
            AuditEvent.ref_type == SNAPSHOT_REF_TYPE,
            AuditEvent.ref_id == snapshot.id,
        )
        .limit(1)
    )
    if event is None or event.actor_kind != "USER":
        return frozenset()
    user = db.get(User, event.actor_id)
    if user is None or not user.active:
        return frozenset()
    after = event.after_json or {}
    figures = after.get("figures")
    if not isinstance(figures, dict):
        return frozenset()
    return frozenset(
        key
        for key, row in bank_rows(snapshot).items()
        if figures.get(key) == row.get("value") and row.get("entered_by") == event.actor_id
    )
