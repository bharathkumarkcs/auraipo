"""Exception-report rows beyond stored exceptions: decided conflicts, disagreeing readings and
policy checks that have not run.

A resolved conflict stays on the report (status RESOLVED) so a reader sees which values disagreed
and that a person chose one. Readings that still disagree, with no conflict raised, are listed for
a person to decide. Nothing here decides anything.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.extract import conflict_items as _conflict_items
from app.models.conflicts import Conflict, ConflictDecision
from app.models.fields import AcceptedValue, FieldCandidate
from app.outputs.labels import field_with_period
from app.readiness.gates import ExceptionRecord, ExceptionSignal, make_exception
from app.review.agreed_facts import disagreeing, rupees_of

CRORE = Decimal(10_000_000)


def _crore(value: Decimal | None) -> str:
    return "not stated" if value is None else f"₹{(value / CRORE):,.2f} crore"


def _resolved_conflicts(db: Session, deal_id: str) -> list[ExceptionRecord]:
    out: list[ExceptionRecord] = []
    rows = db.execute(
        select(Conflict, ConflictDecision, FieldCandidate)
        .join(ConflictDecision, ConflictDecision.conflict_id == Conflict.id)
        .join(FieldCandidate, FieldCandidate.id == ConflictDecision.chosen_candidate_id)
        .where(Conflict.deal_id == deal_id, Conflict.status == "RESOLVED")
        .order_by(Conflict.field_key, Conflict.id)
    ).all()
    for conflict, decision, chosen in rows:
        detail = db.get(_conflict_items.ConflictItemDetail, conflict.id)
        values = (
            f"Readings were {_crore(detail.value_a)} and {_crore(detail.value_b)}. "
            if detail is not None and (detail.value_a is not None or detail.value_b is not None)
            else ""
        )
        record = make_exception(ExceptionSignal(
            category="CONFLICTING",
            ref=conflict.id,
            code="CONFLICT_RESOLVED_BY_PERSON",
            field_key=field_with_period(conflict.field_key, chosen.period_key),
            pdf_page_index=chosen.pdf_page_index,
            action=f"{values}A person chose the reading on page {chosen.pdf_page_index}: "
                   f"{decision.reason.strip()}",
            owner="MAKER",
            severity="LOW",
        ))  # fmt: skip
        out.append(replace(record, status="RESOLVED"))
    return out


_MAX_SHOWN = 4


def _reading_text(row: FieldCandidate) -> str:
    rupees = rupees_of(row)
    if rupees is not None:
        return _crore(rupees)
    if row.value_decimal is not None:
        return f"{row.value_decimal.normalize():,f}"
    text = " ".join((row.value_text or "").split())
    return text if len(text) <= 60 else f"{text[:57]}..."


def _readings_summary(rows: list[FieldCandidate]) -> str:
    """Each distinct value once, with the pages that print it."""
    pages: dict[str, set[int]] = {}
    for row in rows:
        found = pages.setdefault(_reading_text(row), set())
        if row.pdf_page_index is not None:
            found.add(row.pdf_page_index)
    shown = [
        f"{value} (page {', '.join(str(p) for p in sorted(found))})" if found else value
        for value, found in list(pages.items())[:_MAX_SHOWN]
    ]
    return "; ".join(shown)


def _disagreeing_readings(db: Session, deal_id: str) -> list[ExceptionRecord]:
    rows = list(db.scalars(select(FieldCandidate).where(FieldCandidate.deal_id == deal_id)))
    decided = {
        (k, p) for k, p in db.execute(
            select(AcceptedValue.field_key, AcceptedValue.period_key)
            .where(AcceptedValue.deal_id == deal_id)
        ).all()
    }  # fmt: skip
    out: list[ExceptionRecord] = []
    for key, period in disagreeing(rows, decided=decided):
        group = [
            r for r in rows
            if (r.field_key, r.period_key) == (key, period) and r.validation_status == "PENDING"
            and (r.value_decimal is not None or r.value_text)
        ]  # fmt: skip
        out.append(make_exception(ExceptionSignal(
            category="LOW_CONFIDENCE",
            ref="Offer documents",
            code="READINGS_DISAGREE",
            field_key=field_with_period(key, period),
            pdf_page_index=None,
            action=f"The documents print different values: {_readings_summary(group)}. "
                   "Pick the right one in the Evidence map.",
            owner="MAKER",
            severity="MEDIUM",
        )))  # fmt: skip
    return out


def _policy_not_run(open_gates: tuple[str, ...]) -> list[ExceptionRecord]:
    if "RULES_RUN" not in open_gates:
        return []
    return [make_exception(ExceptionSignal(
        category="UNSUPPORTED",
        ref="gate:RULES_RUN",
        code="POLICY_CHECKS_NOT_RUN",
        field_key="Investment policy checks",
        pdf_page_index=None,
        action="The policy and limit tests have not been run, so no breach can be ruled out. "
               "Run them under Numbers and checks.",
        owner="MAKER",
        severity="HIGH",
    ))]  # fmt: skip


def extra_exceptions(
    db: Session, deal_id: str, open_gates: tuple[str, ...]
) -> list[ExceptionRecord]:
    return [
        *_policy_not_run(open_gates),
        *_disagreeing_readings(db, deal_id),
        *_resolved_conflicts(db, deal_id),
    ]
