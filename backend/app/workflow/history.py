"""Read immutable decision records at a recorded cutoff."""

from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.calc import MetricRun
from app.models.documents import Document
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.outputs import NoteSection
from app.models.policy import ComplianceResult, ComplianceRun, PolicyRule
from app.models.review import AuditEvent
from app.workflow.replay import ReplayRecord, replay_as_of

TRANSITION_EVENT = "DEAL_TRANSITION"


def state_as_of(db: Session, deal_id: str, cutoff: datetime) -> str:
    events = db.scalars(
        select(AuditEvent)
        .where(
            AuditEvent.deal_id == deal_id,
            AuditEvent.created_at <= cutoff,
            AuditEvent.action.in_((TRANSITION_EVENT, "OUTPUT_BUILT")),
        )
        .order_by(AuditEvent.seq.desc())
    )
    for event in events:
        payload = event.after_json or {}
        state = payload.get("to") if event.action == TRANSITION_EVENT else payload.get("deal_state")
        if isinstance(state, str):
            return state
    return "CREATED"


def transitions(db: Session, deal_id: str) -> list[AuditEvent]:
    return list(
        db.scalars(
            select(AuditEvent)
            .where(AuditEvent.deal_id == deal_id, AuditEvent.action == TRANSITION_EVENT)
            .order_by(AuditEvent.seq)
        )
    )


def _field_history(db: Session, deal_id: str, cutoff: datetime) -> list[ReplayRecord]:
    rows = db.execute(
        select(AcceptedValue, FieldCandidate, Document)
        .outerjoin(FieldCandidate, FieldCandidate.id == AcceptedValue.candidate_id)
        .outerjoin(Document, Document.id == FieldCandidate.source_document_id)
        .where(AcceptedValue.deal_id == deal_id, AcceptedValue.accepted_at <= cutoff)
    )
    records = []
    for accepted, candidate, document in rows:
        if candidate is not None and candidate.created_at > cutoff:
            continue
        if document is not None and document.created_at > cutoff:
            continue
        payload = {"accepted_value_id": accepted.id}
        if candidate is not None:
            payload.update(
                {
                    "candidate_id": candidate.id,
                    "document_id": candidate.source_document_id or "",
                    "value": (
                        str(candidate.value_decimal)
                        if candidate.value_decimal is not None
                        else candidate.value_text or "Not available"
                    ),
                    "unit": candidate.unit_canonical or "",
                    "page": (
                        "" if candidate.pdf_page_index is None else str(candidate.pdf_page_index)
                    ),
                }
            )
        records.append(
            ReplayRecord(
                "fields",
                f"{accepted.field_key}@{accepted.period_key}",
                f"{accepted.version:012}",
                accepted.accepted_at,
                payload,
            )
        )
    return records


def decision_snapshot(db: Session, deal_id: str, cutoff: datetime) -> dict[str, Any]:
    records = _field_history(db, deal_id, cutoff)
    for metric in db.scalars(
        select(MetricRun).where(
            MetricRun.deal_id == deal_id,
            MetricRun.created_at <= cutoff,
        )
    ):
        records.append(
            ReplayRecord(
                "metrics",
                f"{metric.formula_key}@{metric.period}",
                metric.id,
                metric.created_at,
                {
                    "value": ("" if metric.result_decimal is None else str(metric.result_decimal)),
                    "unit": metric.unit,
                    "status": metric.status,
                    "engine_version": metric.engine_version,
                },
            )
        )
    run = db.scalar(
        select(ComplianceRun)
        .where(
            ComplianceRun.deal_id == deal_id,
            ComplianceRun.created_at <= cutoff,
        )
        .order_by(ComplianceRun.created_at.desc(), ComplianceRun.id.desc())
        .limit(1)
    )
    if run is not None:
        for result, key in db.execute(
            select(ComplianceResult, PolicyRule.rule_key)
            .join(PolicyRule, PolicyRule.id == ComplianceResult.rule_id)
            .where(ComplianceResult.run_id == run.id, ComplianceResult.created_at <= cutoff)
        ):
            records.append(
                ReplayRecord(
                    "verdicts",
                    key,
                    result.id,
                    result.created_at,
                    {
                        "verdict": result.verdict,
                        "reason": result.reason_code,
                        "policy_pack_id": run.pack_id,
                    },
                )
            )
    for section in db.scalars(
        select(NoteSection).where(
            NoteSection.deal_id == deal_id,
            NoteSection.created_at <= cutoff,
        )
    ):
        records.append(
            ReplayRecord(
                "note_sections",
                section.name,
                f"{section.version:012}",
                section.created_at,
                {"section_id": section.id, "status": section.status},
            )
        )
    snapshot: dict[str, Any] = {
        "fields": {},
        "metrics": {},
        "verdicts": {},
        "note_sections": {},
    }
    for (kind, key), record in replay_as_of(tuple(records), cutoff).items():
        snapshot[kind][key] = dict(record.payload)
    return snapshot


def snapshot_diff(before: dict[str, Any], after: dict[str, Any]) -> dict[str, list[Any]]:
    def flatten(snapshot: dict[str, Any]) -> dict[str, Any]:
        return {
            key: value
            for kind, values in snapshot.items()
            for key, value in (
                ((f"{kind}:{name}", item) for name, item in values.items())
                if isinstance(values, dict)
                else ((kind, values),)
            )
        }

    left, right = flatten(before), flatten(after)
    return {
        key: [left.get(key), right.get(key)]
        for key in sorted(left.keys() | right.keys())
        if left.get(key) != right.get(key)
    }
