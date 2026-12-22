"""Extraction routes: start a parse-and-extract job, read its status, read candidates with evidence.

The job runs on the existing outbox worker (`app.worker`); the route enqueues and, unless
`app.state.extract_autorun` is False, runs the worker in a background task. Candidates are read
from `field_candidates`; each carries its page and, for table values, its box. Access: deal and
document confidentiality as in `app.vault.access`; the AI actor may not start a job.
"""

from __future__ import annotations

import re
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.extract.bank_fields import check_mandatory_fields
from app.jobs import enqueue_event, job_to_dict
from app.models.documents import Document
from app.models.fields import FieldCandidate
from app.models.jobs import JobExecution
from app.models.review import User
from app.reading.job import EVENT_TYPE, HANDLER, get_worker, jobs_for_document
from app.review.roles import Action, can_view_confidentiality, require_action
from app.vault.access import audit_user_event, reject_ai, require_deal, require_document

router = APIRouter(prefix="/api/v1", tags=["extract"])

MAX_CANDIDATES = 500
ACTIVE = ("PENDING", "PROCESSING")
DealId = Annotated[str, Path(min_length=1, max_length=36, pattern=r"^[A-Za-z0-9_-]+$")]
DocId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]
_PREFIX = re.compile(r"^[a-z0-9_.]{1,64}$")
_STATUSES = frozenset({"PENDING", "NOT_DISCLOSED"})


def candidate_to_dict(row: FieldCandidate) -> dict[str, Any]:
    box = row.bbox
    value = row.value_decimal if row.value_decimal is not None else row.value_text
    return {
        "candidate_id": row.id,
        "field_key": row.field_key,
        "status": row.validation_status,
        "value": None if value is None else str(value),
        "value_decimal": None if row.value_decimal is None else str(row.value_decimal),
        "value_text": row.value_text,
        "unit_scale": row.scale,
        "period_key": row.period_key,
        "period_end": row.period_end.isoformat() if row.period_end else None,
        "scope": row.scope,
        "source_document_id": row.source_document_id,
        "pdf_page_index": row.pdf_page_index,
        "page_index0": None if row.pdf_page_index is None else row.pdf_page_index - 1,
        "bbox": (
            {"x0": box[0], "top": box[1], "x1": box[2], "bottom": box[3]}
            if box and len(box) == 4
            else None
        ),
        "excerpt": row.display_value,
        "reader": row.reader,
        "extractor_version": row.extractor_version,
        "confidence": str(row.confidence),
    }


def mandatory_warnings(db: Session, actor: User, deal_id: str) -> list[dict[str, str]]:
    """Critical bank fields with no found candidate in the documents this actor may read."""
    roles = [str(r) for r in actor.role_set]
    docs = db.scalars(select(Document).where(Document.deal_id == deal_id)).all()
    visible = [d.id for d in docs if can_view_confidentiality(roles, d.confidentiality)]
    if any(j.status in ACTIVE for d in docs for j in jobs_for_document(db, deal_id, d.id)):
        return []  # deal-wide check: wait until every document has been read
    keys = db.scalars(
        select(FieldCandidate.field_key)
        .where(
            FieldCandidate.deal_id == deal_id,
            FieldCandidate.source_document_id.in_(visible),
            FieldCandidate.validation_status == "PENDING",
        )
        .distinct()
    ).all()
    return [
        {"field_key": w.field_key, "bank_field": w.bank_field, "severity": w.severity,
         "message": w.message}
        for w in check_mandatory_fields(
            keys, document_types=[d.doc_type for d in docs if d.id in visible]
        )
    ]  # fmt: skip


@router.post("/documents/{doc_id}/extract", status_code=202)
def start_extraction(
    request: Request,
    background: BackgroundTasks,
    doc_id: DocId,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.RUN_PIPELINE))],
) -> JSONResponse:
    reject_ai([str(r) for r in actor.role_set], "start an extraction")
    doc, deal = require_document(db, actor, doc_id)
    active = [j for j in jobs_for_document(db, deal.id, doc.id) if j.status in ACTIVE]
    if active:  # one running job per document: a repeat request returns it
        return JSONResponse(status_code=200, content=make_envelope(job_to_dict(active[0])))
    event = enqueue_event(
        db,
        deal_id=deal.id,
        event_type=EVENT_TYPE,
        handler=HANDLER,
        payload={"deal_id": deal.id, "document_id": doc.id, "requested_by": actor.id},
    )
    db.commit()
    audit_user_event(
        request,
        actor,
        deal_id=deal.id,
        action="extract.start",
        ref_type="document",
        ref_id=doc.id,
        after={"job_id": event.id, "sha256": doc.sha256},
    )
    if getattr(request.app.state, "extract_autorun", True):
        background.add_task(get_worker(request.app).drain)
    return JSONResponse(status_code=202, content=make_envelope(job_to_dict(event)))


@router.get("/documents/{doc_id}/extraction")
def extraction_status(
    doc_id: DocId,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    doc, deal = require_document(db, actor, doc_id)
    jobs = jobs_for_document(db, deal.id, doc.id)
    if not jobs:
        raise AppError("NOT_FOUND", "No extraction has been started for this document")
    job = jobs[0]
    done = db.get(JobExecution, (job.id, HANDLER))
    return make_envelope(
        {
            **job_to_dict(job),
            "summary": done.result_json if done else None,
            "mandatory_warnings": (mandatory_warnings(db, actor, deal.id) if done else []),
        }
    )


@router.get("/deals/{deal_id}/candidates")
def list_candidates(
    deal_id: DealId,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
    document_id: Annotated[str | None, Query(max_length=64, pattern=r"^[A-Za-z0-9_-]+$")] = None,
    field_prefix: Annotated[str | None, Query(max_length=64)] = None,
    status: Annotated[str | None, Query(max_length=32)] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_CANDIDATES)] = 100,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
) -> dict[str, Any]:
    require_deal(db, actor, deal_id)
    if field_prefix is not None and not _PREFIX.match(field_prefix):
        raise AppError(
            "VALIDATION_ERROR",
            "field_prefix must be lower-case letters, digits, . or _",
        )
    if status is not None and status not in _STATUSES:
        raise AppError("VALIDATION_ERROR", "status must be PENDING or NOT_DISCLOSED")
    roles = [str(r) for r in actor.role_set]
    docs = db.scalars(select(Document).where(Document.deal_id == deal_id)).all()
    visible = [d.id for d in docs if can_view_confidentiality(roles, d.confidentiality)]
    if document_id is not None:
        if document_id not in visible:
            raise AppError("NOT_FOUND", "Document not found")
        visible = [document_id]
    query = select(FieldCandidate).where(
        FieldCandidate.deal_id == deal_id,
        FieldCandidate.source_document_id.in_(visible),
    )
    if field_prefix:
        query = query.where(FieldCandidate.field_key.startswith(field_prefix, autoescape=True))
    if status:
        query = query.where(FieldCandidate.validation_status == status)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(
        query.order_by(
            FieldCandidate.field_key,
            FieldCandidate.period_key,
            FieldCandidate.pdf_page_index,
            FieldCandidate.id,
        )
        .limit(limit)
        .offset(offset)
    ).all()
    items = [candidate_to_dict(r) for r in rows]
    evidence = [
        {k: i[k] for k in ("candidate_id", "source_document_id", "pdf_page_index", "bbox")}
        for i in items
    ]
    return make_envelope(
        {"items": items, "total": total, "limit": limit, "offset": offset},
        evidence=evidence,
    )
