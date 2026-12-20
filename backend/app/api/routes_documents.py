"""Document vault routes: upload a PDF, list, get (P2 HTTP). Deal and confidentiality limited."""

from __future__ import annotations

from typing import Annotated, Any

import pypdfium2 as pdfium
from fastapi import APIRouter, Depends, File, Form, Path, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.db import get_db
from app.errors import AppError
from app.jobs import job_to_dict
from app.models.fields import FieldCandidate
from app.models.review import User
from app.reading.job import jobs_for_document
from app.reading.pdf import PDFIUM_LOCK
from app.review.roles import Action, can_view_confidentiality, require_action
from app.security.limits import check_pdf_page_count
from app.vault.access import audit_user_event, require_deal, require_document
from app.vault.checks import UploadRejectedError, check_provider_rule, check_upload
from app.vault.registry import Confidentiality, DocType, DocumentRecord, parse_doc_type
from app.vault.service import MAX_PDF_PAGES, blob_root, build_vault, max_upload_bytes
from app.vault.sql_repository import SqlAlchemyRepository
from app.vault.store import BlobStore

router = APIRouter(prefix="/api/v1", tags=["documents"])

MAX_PAGE = 100
CHUNK = 1024 * 1024
DealId = Annotated[str, Path(min_length=1, max_length=36, pattern=r"^[A-Za-z0-9_-]+$")]
DocId = Annotated[str, Path(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")]


def document_to_dict(record: DocumentRecord) -> dict[str, Any]:
    return {
        "doc_id": record.doc_id,
        "deal_id": record.deal_id,
        "filename": record.filename,
        "doc_type": record.doc_type.value,
        "tier": record.tier,
        "version": record.version,
        "confidentiality": record.confidentiality.value,
        "sha256": record.sha256,
        "size_bytes": record.size_bytes,
        "page_count": record.page_count,
        "uploaded_by": record.owner,
        "licence_note": record.licence_note,
        "registered_at": record.registered_at,
    }


_REJECTION_STATUS = {"TOO_LARGE": 413, "CLOUD_PROVIDER_ONLY": 409}


def _rejected(exc: UploadRejectedError) -> AppError:
    status = _REJECTION_STATUS.get(exc.code, 400)
    return AppError("FILE_REJECTED", f"Upload rejected: {exc.code}", http_status=status,
                    details={"reason": exc.code})  # fmt: skip


def _read_limited(file: UploadFile, limit: int) -> bytes:
    """Read the upload in chunks; stop as soon as it is over the limit."""
    buffer = bytearray()
    while chunk := file.file.read(CHUNK):
        buffer += chunk
        if len(buffer) > limit:
            raise AppError("FILE_REJECTED", "Upload rejected: TOO_LARGE", http_status=413,
                           details={"reason": "TOO_LARGE", "limit_bytes": limit})  # fmt: skip
    return bytes(buffer)


def _first_page_text(data: bytes) -> str:
    try:
        with PDFIUM_LOCK:
            pdf = pdfium.PdfDocument(data)
            try:
                page = pdf[0]
                textpage = page.get_textpage()
                try:
                    return str(textpage.get_text_range())[:4000]
                finally:
                    textpage.close()
                    page.close()
            finally:
                pdf.close()
    except Exception:  # noqa: BLE001 - classification is a hint; page count check rejects bad PDFs
        return ""


def _parse_enum[E: (DocType, Confidentiality)](kind: type[E], value: str, name: str) -> E:
    try:
        return kind(value.upper())
    except ValueError:
        raise AppError("VALIDATION_ERROR", f"Unknown {name}") from None


def _parse_doc_type(value: str) -> DocType:
    try:
        return parse_doc_type(value)
    except ValueError:
        raise AppError("VALIDATION_ERROR", "Unknown doc_type") from None


@router.post("/deals/{deal_id}/documents", status_code=201)
def upload_document(
    request: Request,
    deal_id: DealId,
    file: Annotated[UploadFile, File()],
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.CREATE_DEAL_OR_UPLOAD))],
    doc_type: Annotated[str | None, Form(max_length=64)] = None,
    confidentiality: Annotated[str, Form(max_length=32)] = "INTERNAL",
    licence_note: Annotated[str, Form(max_length=1000)] = "",
) -> JSONResponse:
    require_deal(db, actor, deal_id)
    level = _parse_enum(Confidentiality, confidentiality, "confidentiality")
    kind = _parse_doc_type(doc_type) if doc_type else None
    if not can_view_confidentiality([str(r) for r in actor.role_set], level.value):
        raise AppError("ROLE_FORBIDDEN", "Role may not store a document at this level")
    try:
        check_provider_rule(level.value, str(request.app.state.config_registry.get("LLM_MODE")))
    except UploadRejectedError as exc:
        raise _rejected(exc) from exc
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise AppError(
            "FILE_REJECTED",
            "Only PDF files are accepted",
            details={"reason": "NOT_PDF"},
        )
    limit = max_upload_bytes()
    data = _read_limited(file, limit)
    try:
        check_upload(data, filename, limit)
    except UploadRejectedError as exc:
        raise _rejected(exc) from exc
    with PDFIUM_LOCK:
        pages = check_pdf_page_count(data, max_pages=MAX_PDF_PAGES)
    vault = build_vault(request.app.state.session_factory)
    args: dict[str, Any] = {
        "owner": actor.id, "licence_note": licence_note, "deal_id": deal_id,
        "first_page_text": _first_page_text(data), "confidentiality": level,
        "doc_type": kind, "page_count": pages,
    }  # fmt: skip
    try:
        record, created = vault.register(data, filename, **args)
    except IntegrityError:  # a parallel identical upload won the insert: report it as a duplicate
        record, created = vault.register(data, filename, **args)
    audit_user_event(
        request,
        actor,
        deal_id=deal_id,
        action="document.upload" if created else "document.upload_duplicate",
        ref_type="document",
        ref_id=record.doc_id,
        after={
            "filename": record.filename, "sha256": record.sha256, "size_bytes": record.size_bytes,
            "doc_type": record.doc_type.value, "tier": record.tier,
            "confidentiality": record.confidentiality.value, "page_count": record.page_count,
        },
    )  # fmt: skip
    body = make_envelope(
        {**document_to_dict(record), "duplicate": not created},
        exceptions=(
            [] if created else [{"category": "INFO", "code": "DUPLICATE", "ref": record.doc_id}]
        ),
    )
    return JSONResponse(status_code=201 if created else 200, content=body)


@router.get("/deals/{deal_id}/documents")
def list_documents(
    request: Request,
    deal_id: DealId,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 50,
    offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
) -> dict[str, Any]:
    require_deal(db, actor, deal_id)
    roles = [str(r) for r in actor.role_set]
    records = SqlAlchemyRepository(request.app.state.session_factory).for_deal(
        deal_id, limit=limit, offset=offset
    )
    visible = [r for r in records if can_view_confidentiality(roles, r.confidentiality.value)]
    return make_envelope(
        {
            "items": [document_to_dict(r) for r in visible],
            "limit": limit,
            "offset": offset,
        }
    )


@router.get("/documents/{doc_id}")
def get_document(
    request: Request,
    doc_id: DocId,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    require_document(db, actor, doc_id)
    record = build_vault(request.app.state.session_factory).get(doc_id)
    return make_envelope(document_to_dict(record))


@router.get("/documents/{doc_id}/status")
def document_status(
    request: Request,
    doc_id: DocId,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """Where a document stands: pages, OCR flag, blob present, extraction job, candidate count."""
    doc, deal = require_document(db, actor, doc_id)
    vault = build_vault(request.app.state.session_factory)
    record = vault.get(doc_id)
    jobs = jobs_for_document(db, deal.id, doc.id)
    job = jobs[0] if jobs else None
    verifications = [h for h in vault.history(doc_id) if h[0].startswith("checksum_")]
    count = db.scalar(
        select(func.count())
        .select_from(FieldCandidate)
        .where(FieldCandidate.source_document_id == doc.id)
    )
    return make_envelope(
        {
            "doc_id": doc.id,
            "doc_type": record.doc_type.value,
            "page_count": doc.page_count,
            "ocr_status": doc.ocr_status,
            "blob_present": BlobStore(blob_root()).path_for(doc.sha256).is_file(),
            "extraction": None if job is None else job_to_dict(job),
            "candidates": int(count or 0),
            "last_verified": (
                {"event": verifications[-1][0], "by": verifications[-1][1]}
                if verifications
                else None
            ),
        }
    )


@router.post("/documents/{doc_id}/verify")
def verify_document(
    request: Request,
    doc_id: DocId,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """Re-hash the stored file against its registered checksum. A mismatch is a result (200)."""
    doc, deal = require_document(db, actor, doc_id)
    ok = build_vault(request.app.state.session_factory).verify(doc_id, actor=actor.id)
    audit_user_event(
        request,
        actor,
        deal_id=deal.id,
        action="document.verify",
        ref_type="document",
        ref_id=doc.id,
        after={"verified": ok, "sha256": doc.sha256},
    )
    return make_envelope(
        {"doc_id": doc.id, "verified": ok, "sha256": doc.sha256},
        exceptions=(
            [] if ok else [{"category": "INTEGRITY", "code": "CHECKSUM_MISMATCH", "ref": doc.id}]
        ),
    )
