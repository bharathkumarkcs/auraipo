"""Enter and read the bank's own figures used by the public regulation checks.

A person (maker or checker, never the AI) types the figures with an as-on date.
Each entry is a new dated exposure snapshot, so earlier figures are never
changed, and every entry is written to the audit trail.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from fastapi import Path as ApiPath
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.models.base import new_uuid, utc_now
from app.models.policy import ExposureSnapshot
from app.models.review import User
from app.policy.bank_figure_store import (
    BANK_FIGURES_ENTERED,
    SNAPSHOT_REF_TYPE,
    bank_rows,
    latest_bank_figures,
)
from app.policy.bank_figures import (
    BankFigureError,
    bank_figure_keys,
    label_for,
    parse_figure,
    unit_for,
)
from app.policy.catalog import PolicyCatalogError, load_policy_catalog
from app.review.roles import Action, require_action
from app.workflow.deal_access import (
    ID_PATTERN,
    record_audit_event,
    require_deal_access,
    require_human_action,
)

router = APIRouter(prefix="/api/v1", tags=["policy"])

# Dates are entered in Indian time; "today" in India can be "tomorrow" in UTC.
_BANK_DAY_OFFSET = dt.timedelta(hours=5, minutes=30)
_DealIdPath = Annotated[str, ApiPath(min_length=1, max_length=64, pattern=ID_PATTERN)]


class BankFiguresBody(BaseModel):
    as_on_date: dt.date
    figures: dict[str, Annotated[str, Field(min_length=1, max_length=24)]] = Field(
        min_length=1, max_length=20
    )
    note: str = Field(default="", max_length=500)


def _known_keys() -> tuple[str, ...]:
    try:
        catalog = load_policy_catalog()
    except PolicyCatalogError as exc:
        raise AppError("STATE_INVALID", "Policy packs could not be loaded") from exc
    return bank_figure_keys(source.pack for source in catalog.values())


def _payload(snapshot: ExposureSnapshot | None, keys: tuple[str, ...]) -> dict[str, Any]:
    rows = bank_rows(snapshot)
    entered = next(iter(rows.values()), {})
    return {
        "as_on_date": snapshot.as_on_date.isoformat() if snapshot and rows else None,
        "snapshot_id": snapshot.id if snapshot and rows else None,
        "entered_by": entered.get("entered_by"),
        "entered_at": entered.get("entered_at"),
        "figures": [
            {
                "key": key,
                "label": label_for(key),
                "unit": unit_for(key),
                "value": rows.get(key, {}).get("value"),
            }
            for key in keys
        ],
    }


@router.get("/deals/{deal_id}/bank-figures")
def get_bank_figures(
    deal_id: _DealIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """The bank figures the public checks need, and the latest values a person entered."""
    require_deal_access(db, deal_id, actor)
    return make_envelope(_payload(latest_bank_figures(db, deal_id), _known_keys()))


@router.put("/deals/{deal_id}/bank-figures")
def put_bank_figures(
    deal_id: _DealIdPath,
    body: BankFiguresBody,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.ACCEPT_OR_CORRECT_VALUE))],
) -> dict[str, Any]:
    """Store the bank's own figures as a new dated snapshot (a person only, audited)."""
    require_human_action(actor, Action.ACCEPT_OR_CORRECT_VALUE)
    require_deal_access(db, deal_id, actor)
    if body.as_on_date > (utc_now() + _BANK_DAY_OFFSET).date():
        raise AppError("VALIDATION_ERROR", "The as-on date cannot be in the future")
    previous = latest_bank_figures(db, deal_id)
    if previous is not None and body.as_on_date < previous.as_on_date:
        raise AppError(
            "VALIDATION_ERROR",
            "The as-on date is older than the figures already entered; use that date or later",
        )
    keys = _known_keys()
    values: dict[str, str] = {}
    for key, raw in body.figures.items():
        if key not in keys:
            raise AppError("VALIDATION_ERROR", "Unknown bank figure", ref=key[:64])
        try:
            values[key] = str(parse_figure(key, raw))
        except BankFigureError as exc:
            raise AppError("VALIDATION_ERROR", str(exc), ref=key) from exc

    before = {key: row.get("value") for key, row in bank_rows(previous).items()}
    entered_at = utc_now().isoformat()
    snapshot = ExposureSnapshot(
        id=new_uuid(),
        deal_id=deal_id,
        as_on_date=body.as_on_date,
        rows=[
            {
                "key": key,
                "value": value,
                "entered_by": actor.id,
                "entered_at": entered_at,
            }
            for key, value in sorted(values.items())
        ],
    )
    db.add(snapshot)
    db.commit()
    audit_seq = record_audit_event(
        db,
        deal_id=deal_id,
        actor_id=actor.id,
        actor_kind="USER",
        action=BANK_FIGURES_ENTERED,
        ref_type=SNAPSHOT_REF_TYPE,
        ref_id=snapshot.id,
        before_json={"figures": before},
        after_json={"as_on_date": body.as_on_date.isoformat(), "figures": values},
        reason=body.note.strip() or "Bank figures entered by a person",
    )
    result = _payload(snapshot, keys)
    result["audit_seq"] = audit_seq
    return make_envelope(result)
