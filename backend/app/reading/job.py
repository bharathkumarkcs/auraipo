"""Parse-and-extract as an outbox job: the pipeline result becomes write-once FieldCandidate rows.

The handler is idempotent per document and extractor version: when candidates of this version
already exist for the document it stores nothing and says so. Errors that leave the handler carry
the error class only (no message, path or trace). `pdf_page_index` is stored 1-based (the vault
boundary rule of app.reading.pdf); the API also returns the 0-based `page_index0`.
"""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.extract.candidate_store import (
    UNIT_BY_SCALE,
    conflict_items_across_documents,
    conflict_items_from_cross_failures,
    conflict_items_from_footing,
    conflict_items_from_second_reader,
    file_conflict_items,
)
from app.extract.facts_common import canonical_unit_for_key
from app.extract.offer_checks import offer_conflict_items
from app.models.base import utc_now
from app.models.fields import FieldCandidate
from app.models.jobs import OutboxEvent
from app.reading.companion_job import (
    is_companion_document,
    is_offer_document,
    read_companion,
    store_outcome,
    summarise_outcome,
    unsupported_summary,
)
from app.reading.ocr_engine import OcrFactory, ocr_factory_for
from app.reading.pipeline import (
    EXTRACTOR_VERSION,
    NOT_DISCLOSED,
    OCR_FLAG,
    ExtractedCandidate,
    PipelineResult,
    run_ocr_pass,
    run_pipeline,
    with_ocr,
)
from app.review.audit_chain import append_audit_event
from app.runtime_config import ConfigRegistry
from app.vault.registry import DocumentRecord
from app.vault.service import blob_root, build_vault
from app.vault.store import BlobStore
from app.worker import JobHandler, OutboxWorker

HANDLER = "reading.parse_extract"
EVENT_TYPE = "extract.requested"
SYSTEM_ACTOR = "system"
EXCERPT_LIMIT = 128
OCR_READER = "OCR"


class _Settings(Protocol):
    def get(self, key: str) -> Any: ...


def ocr_options(settings: _Settings) -> tuple[OcrFactory | None, int]:
    """The OCR engine factory and render DPI from the OCR_ENGINE and OCR_DPI settings."""
    return ocr_factory_for(str(settings.get("OCR_ENGINE"))), int(settings.get("OCR_DPI"))


def to_row(c: ExtractedCandidate, deal_id: str, document_id: str) -> FieldCandidate:
    return FieldCandidate(
        deal_id=deal_id,
        field_key=c.field_key,
        value_decimal=c.value_decimal,
        value_text=c.value_text,
        display_value=c.excerpt[:EXCERPT_LIMIT] or None,
        scale=str(c.unit_scale) if c.unit_scale else None,
        unit_canonical=canonical_unit_for_key(c.field_key)
        or (UNIT_BY_SCALE.get(c.unit_scale) if c.unit_scale else None),
        period_key=c.period_key,
        period_end=c.period_end,
        scope=c.scope,
        source_document_id=document_id,
        pdf_page_index=c.page_index0 + 1,
        bbox=[c.box.x0, c.box.top, c.box.x1, c.box.bottom] if c.box else None,
        reader=OCR_READER if OCR_FLAG in c.flags else "A",
        extractor_version=EXTRACTOR_VERSION,
        confidence=c.confidence if isinstance(c.confidence, Decimal) else Decimal("0"),
        validation_status="NOT_DISCLOSED" if c.status == NOT_DISCLOSED else "PENDING",
        created_at=utc_now(),
    )


def _already_extracted(session: Session, document_id: str) -> int:
    return int(
        session.scalar(
            select(func.count())
            .select_from(FieldCandidate)
            .where(
                FieldCandidate.source_document_id == document_id,
                FieldCandidate.extractor_version == EXTRACTOR_VERSION,
            )
        )
        or 0
    )


def summarise(result: PipelineResult) -> dict[str, Any]:
    cands = result.candidates
    return {
        "pdf_pages": result.pdf_pages,
        "routing": result.routing,
        "ocr_pages_read": result.ocr_pages_read,
        "ocr_pages_unreadable": result.ocr_pages_unreadable,
        "ocr_pages_pending": result.routing.get("OCR", 0)
        - result.ocr_pages_read
        - result.ocr_pages_unreadable,
        "statement_pages": list(result.statement_pages),
        "candidates": len(cands),
        "financial": sum(c.kind == "financial" for c in cands),
        "facts": sum(c.kind == "fact" for c in cands),
        "not_disclosed": sum(c.status == NOT_DISCLOSED for c in cands),
        "unmapped_rows": result.unmapped_rows,
        "crashes": [c.model_dump() for c in result.crashes],
        "seconds": result.seconds,
    }


def _run_offer(session_factory: sessionmaker[Session], deal_id: str, document_id: str,
               path: Path) -> dict[str, Any]:  # fmt: skip
    result = run_pipeline(path)
    _store(session_factory, result.candidates, deal_id, document_id)
    _file_offer_checks(session_factory, result, deal_id, document_id)
    if result.ocr_pages:
        factory, dpi = ocr_options(ConfigRegistry(session_factory))
        if factory is not None:
            ocr = run_ocr_pass(path, result.ocr_pages, factory, dpi)
            _store(session_factory, ocr.candidates, deal_id, document_id)
            result = with_ocr(result, ocr)
    return {**summarise(result), "status": "COMPLETED"}


def _file_offer_checks(
    session_factory: sessionmaker[Session],
    result: PipelineResult,
    deal_id: str,
    document_id: str,
) -> None:
    """Open a conflict for each failed offer-term or statement footing check, so a person looks
    before accepting. A footing failure also flags the terms (FOOTING_FAIL) at read time.
    """
    candidates = result.candidates
    items = [
        *offer_conflict_items(candidates, []),
        *conflict_items_from_footing(result.footings),
        *conflict_items_from_cross_failures(result.cross_failures),
        *conflict_items_from_second_reader(result.second_reader),
    ]
    with session_factory() as session:
        companion = _companion_period_rows(session, deal_id, document_id)
        if not items and not companion:
            return
        rows = session.scalars(
            select(FieldCandidate).where(
                FieldCandidate.deal_id == deal_id,
                FieldCandidate.source_document_id == document_id,
            )
        ).all()
        file_conflict_items(
            session,
            deal_id=deal_id,
            items=[
                *offer_conflict_items(candidates, list(rows)),
                *conflict_items_from_footing(result.footings, list(rows)),
                *conflict_items_from_cross_failures(result.cross_failures, list(rows)),
                *conflict_items_from_second_reader(result.second_reader, list(rows)),
                *conflict_items_across_documents(companion, list(rows)),
            ],
        )
        session.commit()


def _companion_period_rows(
    session: Session, deal_id: str, document_id: str
) -> list[FieldCandidate]:
    """Period figures already read from other documents of the deal (a rating rationale's PAT),
    so they are compared with this offer document whichever file was read first."""
    return list(
        session.scalars(
            select(FieldCandidate).where(
                FieldCandidate.deal_id == deal_id,
                FieldCandidate.source_document_id != document_id,
                FieldCandidate.reader.in_(("RULE", "OCR")),
                FieldCandidate.value_decimal.is_not(None),
                FieldCandidate.period_end.is_not(None),
            )
        ).all()
    )


def _store(session_factory: sessionmaker[Session], candidates: Sequence[ExtractedCandidate],
           deal_id: str, document_id: str) -> None:  # fmt: skip
    """Commit one pass, so text-layer fields are usable before the slower OCR pass (FR-RD-10)."""
    if not candidates:
        return
    with session_factory() as session:
        session.add_all([to_row(c, deal_id, document_id) for c in candidates])
        session.commit()


def _run_companion(session_factory: sessionmaker[Session], deal_id: str, record: DocumentRecord,
                   path: Path) -> dict[str, Any]:  # fmt: skip
    factory, dpi = ocr_options(ConfigRegistry(session_factory))
    outcome = read_companion(
        record.doc_type, path, document_id=record.doc_id, rank=record.tier,
        ocr_factory=factory, dpi=dpi,
    )  # fmt: skip
    with session_factory() as session:
        rows = store_outcome(session, deal_id, record.doc_id, outcome)
        session.commit()
        return summarise_outcome(outcome, rows)


def _dispatch(session_factory: sessionmaker[Session], deal_id: str, record: DocumentRecord,
              path: Path) -> tuple[str, dict[str, Any]]:  # fmt: skip
    """Pick the path by the vault document type; a type with no reader is never run as an offer."""
    if is_offer_document(record.doc_type):
        return "extract.completed", _run_offer(session_factory, deal_id, record.doc_id, path)
    if is_companion_document(record.doc_type):
        return "extract.completed", _run_companion(session_factory, deal_id, record, path)
    return "extract.unsupported_type", unsupported_summary(record.doc_type)


def make_handler(session_factory: sessionmaker[Session]) -> JobHandler:
    def handle(payload: dict[str, Any]) -> dict[str, Any]:
        deal_id, document_id = str(payload["deal_id"]), str(payload["document_id"])
        try:
            vault = build_vault(session_factory)
            record = vault.get(document_id)
            vault.read(document_id)  # checksum verified before parsing
            with session_factory() as session:
                existing = _already_extracted(session, document_id)
            if existing:
                return {"skipped": "already extracted", "candidates": existing}
            path = BlobStore(blob_root()).path_for(record.sha256)
            action, summary = _dispatch(session_factory, deal_id, record, path)
            summary = {**summary, "doc_type": record.doc_type.value}
            append_audit_event(
                session_factory,
                deal_id=deal_id,
                actor_id=SYSTEM_ACTOR,
                actor_kind="SYSTEM",
                action=action,
                ref_type="document",
                ref_id=document_id,
                after_json={
                    k: summary[k] for k in ("doc_type", "candidates", "status") if k in summary
                },
            )
            return summary
        except Exception as exc:  # noqa: BLE001 - only the class leaves the handler
            raise RuntimeError(f"extraction failed: {type(exc).__name__}") from None

    return handle


def jobs_for_document(db: Session, deal_id: str, document_id: str) -> list[OutboxEvent]:
    """Extraction jobs of one document, newest first."""
    rows = db.scalars(
        select(OutboxEvent)
        .where(OutboxEvent.deal_id == deal_id, OutboxEvent.handler == HANDLER)
        .order_by(OutboxEvent.created_at.desc())
    ).all()
    return [r for r in rows if r.payload_json.get("document_id") == document_id]


def get_worker(app: FastAPI) -> OutboxWorker:
    worker: OutboxWorker | None = getattr(app.state, "outbox_worker", None)
    if worker is None:
        worker = OutboxWorker(app.state.session_factory)
        worker.register(HANDLER, make_handler(app.state.session_factory))
        app.state.outbox_worker = worker
    return worker
