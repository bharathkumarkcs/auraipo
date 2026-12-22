"""Companion documents in the extraction job: read by document type, store as candidates.

The job handler (`app.reading.job`) sends offer documents down the offer pipeline and every
other supported type here. Each reader returns candidates with the page, the verbatim quote and
source `RULE`; they are stored through the candidate store tables as write-once rows. Nothing is
chosen between documents: a value that differs between two documents, or a footing check that
fails in an anchor table, becomes a conflict item for the human queue.

A field the reader looked for and did not find is listed in the job summary (`not_found`); it is
never stored as a value.
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.conflicts.detector import SCALE
from app.extract.anchor_letter import (
    AnchorLetter,
    anchor_letter_candidates,
    read_anchor_letter_layout,
)
from app.extract.anchor_table import (
    AnchorInvestorEntry,
    AnchorTableResult,
    map_investor_category,
    read_anchor_table,
)
from app.extract.bank_fields import confidence_for_basis
from app.extract.candidate_store import (
    ConflictItem,
    assess_agreement,
    conflict_items_across_documents,
    conflict_items_from_agreement,
    conflict_items_from_dates,
    file_conflict_items,
    period_key_of,
)
from app.extract.companion_documents import (
    NOT_FOUND,
    SUPPORTED_COMPANION_TYPES,
    CompanionCandidate,
    prints_offer_terms,
    read_companion_document,
)
from app.extract.facts_common import NOT_DISCLOSED
from app.models.base import utc_now
from app.models.fields import FieldCandidate
from app.reading.ocr import ocr_page
from app.reading.ocr_engine import OcrFactory
from app.reading.pdf import PdfFile
from app.reading.pipeline import EXTRACTOR_VERSION
from app.reading.public_snapshot import (
    TIMESTAMP_MISSING_FLAG,
    SnapshotImportResult,
    parse_snapshot_pages,
)
from app.vault.registry import DocType

OFFER_TYPES: frozenset[DocType] = frozenset({DocType.RHP, DocType.DRHP, DocType.EXCHANGE_FILING})
ANCHOR_TYPES: frozenset[DocType] = frozenset({DocType.ANCHOR_LETTER, DocType.ANCHOR_ALLOCATION})
SNAPSHOT_TYPES: frozenset[DocType] = frozenset({DocType.PUBLIC_SNAPSHOT, DocType.WEB_SNAPSHOT})
COMPANION_TYPES: frozenset[DocType] = SUPPORTED_COMPANION_TYPES | SNAPSHOT_TYPES
UNSUPPORTED_STATUS = "UNSUPPORTED_DOCUMENT_TYPE"
INVESTORS_KEY = "anchor.investors"
READER = "RULE"
OCR_READER = "OCR"
OCR_FLAG = "OCR_TEXT"
MIN_TEXT_CHARS = 40  # fewer readable letters and digits than this: the page is a scan
DEFAULT_OCR_DPI = 200
OFFER_READER = "A"  # the offer document pipeline
# Issue terms every document of an issue must print alike (brief Task 3, source hierarchy): an
# offer document value that differs from a companion document is a conflict for a person.
CROSS_CHECK_KEYS: frozenset[str] = frozenset(
    {
        "issue.price_band_floor",
        "issue.price_band_cap",
        "issue.lot_size",
        "issue.face_value",
        "issue.ofs_shares",
        "issue.fresh_shares",
        "issue.employee_discount_per_share",
        "issue.employee_reservation_shares",
    }
)
EXCERPT_LIMIT = 128
UNIT_LIMIT = 32


@dataclass(frozen=True)
class CompanionOutcome:
    """What the readers found in one document (nothing here is stored yet)."""

    doc_type: DocType
    candidates: tuple[CompanionCandidate, ...]
    not_found: tuple[str, ...]
    flags: tuple[str, ...] = ()
    caveat: str = ""
    anchor_table: AnchorTableResult | None = None


def is_offer_document(doc_type: DocType) -> bool:
    return doc_type in OFFER_TYPES


def is_companion_document(doc_type: DocType) -> bool:
    return doc_type in COMPANION_TYPES


def _split(
    found: list[CompanionCandidate],
) -> tuple[list[CompanionCandidate], list[str]]:
    kept = [c for c in found if c.status != NOT_FOUND]
    return kept, [c.key for c in found if c.status == NOT_FOUND]


def _decimal_of(candidates: list[CompanionCandidate], key: str) -> Decimal | None:
    return next((c.decimal_value for c in candidates if c.key == key), None)


def _read_anchor(
    doc_type: DocType, pages: list[str], document_id: str, rank: int
) -> CompanionOutcome:
    found = read_companion_document(
        doc_type, pages, document_id=document_id, tiers={doc_type: rank}
    )
    kept, missing = _split(found)
    unit_of = {c.key: c.detector_unit() for c in kept}
    amount = _decimal_of(kept, "anchor.total_amount")
    table = read_anchor_table(
        pages,
        expected_total_shares=_decimal_of(kept, "anchor.total_shares"),
        expected_total_amount=(amount if unit_of.get("anchor.total_amount") == "INR" else None),
    )
    if not table.investors:
        # The standard letter to the exchanges: numbered rows, a TOTAL row, category sentences.
        letter = read_anchor_letter_layout(pages)
        if letter.rows:
            have = {c.key for c in kept}
            extra = [
                c
                for c in anchor_letter_candidates(letter, doc_type, rank, document_id)
                if c.key not in have
            ]
            kept = [*kept, *extra]
            missing = [key for key in missing if key not in {c.key for c in extra}]
            table = _letter_table(letter, table)
    return CompanionOutcome(doc_type, tuple(kept), tuple(missing), anchor_table=table)


def _letter_table(letter: AnchorLetter, empty: AnchorTableResult) -> AnchorTableResult:
    """The anchor letter's rows in the investor-list contract (category from the name only)."""
    investors = tuple(
        AnchorInvestorEntry(
            name=row.name,
            category=map_investor_category(investor_name=row.name),
            shares=str(row.shares),
            price=str(row.price),
            amount=str(row.amount),
            scheme_count="",
            page_index=row.page_index,
            quote=row.quote,
        )
        for row in letter.rows
    )
    notes = () if letter.footing_ok else ("Anchor rows do not add up to the TOTAL row",)
    return dataclasses.replace(
        empty,
        investors=investors,
        investors_json=json.dumps([item.to_contract_dict() for item in investors]),
        total_shares=letter.total_shares,
        total_amount=letter.total_amount,
        notes=(*empty.notes, *notes),
    )


def _read_snapshot(
    pages: list[str], doc_type: DocType, document_id: str, rank: int
) -> CompanionOutcome:
    result: SnapshotImportResult = parse_snapshot_pages(
        pages, document_id=document_id, source_rank=rank
    )
    flags = {f for c in result.candidates for f in c.flags}
    if not result.metadata.captured_at:
        flags.add(TIMESTAMP_MISSING_FLAG)
    return CompanionOutcome(
        doc_type,
        tuple(result.candidates),
        (),
        flags=tuple(sorted(flags)),
        caveat=result.metadata.caveat,
    )


def is_scanned_text(text: str) -> bool:
    """True when a page has too few readable letters or digits (no text layer, or a text layer
    of unmapped glyphs that extracts as replacement characters)."""
    return sum(ch.isalnum() for ch in text) < MIN_TEXT_CHARS


def _ocr_scanned_pages(
    pdf: PdfFile, pages: list[str], factory: OcrFactory | None, dpi: int,
    stop_after: Callable[[str], bool] | None = None,
) -> frozenset[int]:  # fmt: skip
    """Replace the text of pages with no text layer by OCR lines; returns the pages read.

    `stop_after` ends the OCR pass after the first page whose text it accepts (a price band
    advert prints its terms on the first page; the pages after it repeat the offer document).
    The pages left unread are named in the summary flags.
    """
    if factory is None:
        return frozenset()
    scanned = [i for i, text in enumerate(pages) if is_scanned_text(text)]
    if not scanned:
        return frozenset()
    engine = factory()
    read: set[int] = set()
    for index in scanned:
        result = ocr_page(engine, pdf.render_png(index, dpi=dpi), dpi=dpi)
        text = "\n".join(line.text for line in result.lines) or result.ocr_text
        if not result.unreadable and text.strip():
            pages[index] = text
            read.add(index)
            if stop_after is not None and stop_after(text):
                break
    return frozenset(read)


def _skipped_ocr_flags(pages: list[str], ocr_pages: frozenset[int]) -> tuple[str, ...]:
    """Name the scanned pages left unread, so the summary shows they were not looked at."""
    skipped = [
        i + 1 for i, text in enumerate(pages) if i not in ocr_pages and is_scanned_text(text)
    ]
    return (f"OCR_NOT_RUN_ON_PAGES:{','.join(map(str, skipped))}",) if skipped else ()


def _flag_ocr(outcome: CompanionOutcome, ocr_pages: frozenset[int]) -> CompanionOutcome:
    """Values read from OCR pages carry the OCR flag, so a person checks them."""
    if not ocr_pages:
        return outcome
    candidates = tuple(
        (dataclasses.replace(c, flags=(*c.flags, OCR_FLAG)) if c.page_index in ocr_pages else c)
        for c in outcome.candidates
    )
    return dataclasses.replace(
        outcome, candidates=candidates, flags=tuple(sorted({*outcome.flags, OCR_FLAG}))
    )


def read_companion(
    doc_type: DocType,
    path: Path,
    *,
    document_id: str,
    rank: int,
    ocr_factory: OcrFactory | None = None,
    dpi: int = DEFAULT_OCR_DPI,
) -> CompanionOutcome:
    """Read one supported companion document. `rank` is the vault tier of the document.

    Pages with no text layer (scans such as newspaper adverts) are read by OCR when an engine is
    configured; values found there are flagged for review.
    """
    if doc_type not in COMPANION_TYPES:
        raise ValueError(f"unsupported companion document type: {doc_type.value}")
    with PdfFile(path) as pdf:  # the vault stores uploads (PDF only) under their checksum
        pages = pdf.all_text()
        stop = prints_offer_terms if doc_type == DocType.PRICE_BAND_AD else None
        ocr_pages = _ocr_scanned_pages(pdf, pages, ocr_factory, dpi, stop_after=stop)
        skipped = _skipped_ocr_flags(pages, ocr_pages)
    if doc_type in SNAPSHOT_TYPES:
        return _flag_ocr(_read_snapshot(pages, doc_type, document_id, rank), ocr_pages)
    if doc_type in ANCHOR_TYPES:
        return _flag_ocr(_read_anchor(doc_type, pages, document_id, rank), ocr_pages)
    found = read_companion_document(
        doc_type, pages, document_id=document_id, tiers={doc_type: rank}
    )
    kept, missing = _split(found)
    return _flag_ocr(
        CompanionOutcome(doc_type, tuple(kept), tuple(missing), flags=skipped), ocr_pages
    )


def _scale_of(c: CompanionCandidate) -> str | None:
    """The rupee scale of a crore, lakh or million figure, so it is shown with its unit."""
    unit = c.detector_unit() if c.decimal_value is not None else ""
    return str(int(SCALE[unit])) if unit in SCALE and unit != "INR" else None


def _period_end(period: str) -> date | None:
    """The end date of a period key such as FULL_YEAR:2026-03-31; None for a fact of the issue."""
    return date.fromisoformat(period.rsplit(":", 1)[-1]) if period else None


def _row(
    deal_id: str, document_id: str, c: CompanionCandidate, *, value_text: str | None
) -> FieldCandidate:
    return FieldCandidate(
        deal_id=deal_id,
        field_key=c.key,
        value_decimal=c.decimal_value,
        value_text=value_text,
        unit_canonical=c.detector_unit() if c.decimal_value is not None else None,
        scale=_scale_of(c),
        display_value=c.quote[:EXCERPT_LIMIT] or None,
        display_unit=c.unit[:UNIT_LIMIT] or None,
        period_key=c.period or period_key_of(None),
        period_end=_period_end(c.period),
        scope=c.scope or None,
        source_document_id=document_id,
        pdf_page_index=c.page_index + 1,
        reader=OCR_READER if OCR_FLAG in c.flags else READER,
        extractor_version=EXTRACTOR_VERSION,
        confidence=confidence_for_basis("rule"),
        validation_status="NOT_DISCLOSED" if c.status == NOT_DISCLOSED else "PENDING",
        created_at=utc_now(),
    )


def candidate_rows(
    deal_id: str, document_id: str, outcome: CompanionOutcome
) -> list[FieldCandidate]:
    """One write-once row per found candidate, plus the investor list of an anchor table."""
    rows = [
        _row(
            deal_id,
            document_id,
            c,
            value_text=None if c.decimal_value is not None else c.value,
        )
        for c in outcome.candidates
    ]
    table = outcome.anchor_table
    if table is not None and table.investors:
        first = table.investors[0]
        lead = CompanionCandidate(
            key=INVESTORS_KEY,
            value=table.investors_json,
            page_index=first.page_index,
            quote=first.quote,
            doc_type=outcome.doc_type,
            source_rank=0,
        )
        rows.append(_row(deal_id, document_id, lead, value_text=table.investors_json))
    return rows


def _link(items: tuple[ConflictItem, ...], rows: list[FieldCandidate]) -> list[ConflictItem]:
    """Attach the stored candidate of the same field to each footing conflict."""
    by_key = {r.field_key: r.id for r in rows}
    return [
        (
            dataclasses.replace(i, candidate_ids=(by_key[i.field_key],))
            if i.field_key in by_key
            else i
        )
        for i in items
    ]


def store_outcome(
    session: Session, deal_id: str, document_id: str, outcome: CompanionOutcome
) -> list[FieldCandidate]:
    """Add the rows and file the conflicts they cause. The caller commits."""
    rows = candidate_rows(deal_id, document_id, outcome)
    session.add_all(rows)
    session.flush()
    items: list[ConflictItem] = []
    if outcome.anchor_table is not None:
        items.extend(_link(outcome.anchor_table.conflicts, rows))
    keys = {r.field_key for r in rows}
    same_field = session.scalars(
        select(FieldCandidate).where(
            FieldCandidate.deal_id == deal_id,
            FieldCandidate.value_decimal.is_not(None),
            or_(
                FieldCandidate.reader.in_((READER, OCR_READER))
                & FieldCandidate.field_key.in_(keys),
                (FieldCandidate.reader == OFFER_READER)
                & FieldCandidate.field_key.in_(keys & CROSS_CHECK_KEYS),
            ),
        )
    ).all()
    items.extend(conflict_items_from_agreement(assess_agreement(same_field)))
    periodic = [r for r in rows if r.value_decimal is not None and r.period_end is not None]
    if periodic:
        offer_rows = session.scalars(
            select(FieldCandidate).where(
                FieldCandidate.deal_id == deal_id,
                FieldCandidate.reader == OFFER_READER,
                FieldCandidate.value_decimal.is_not(None),
                FieldCandidate.field_key.in_({r.field_key for r in periodic}),
                FieldCandidate.period_key.in_({r.period_key for r in periodic}),
            )
        ).all()
        items.extend(conflict_items_across_documents(periodic, offer_rows))
    dated = session.scalars(
        select(FieldCandidate).where(
            FieldCandidate.deal_id == deal_id,
            FieldCandidate.reader == READER,
            FieldCandidate.value_decimal.is_(None),
            FieldCandidate.value_text.is_not(None),
            FieldCandidate.validation_status == "PENDING",
            FieldCandidate.field_key.in_({r.field_key for r in rows}),
        )
    ).all()
    items.extend(conflict_items_from_dates(dated))
    file_conflict_items(session, deal_id=deal_id, items=items)
    return rows


def summarise_outcome(outcome: CompanionOutcome, rows: list[FieldCandidate]) -> dict[str, Any]:
    return {
        "status": "COMPLETED",
        "doc_type": outcome.doc_type.value,
        "candidates": len(rows),
        "not_found": list(outcome.not_found),
        "flags": list(outcome.flags),
        "caveat": outcome.caveat,
        "conflicts": len(outcome.anchor_table.conflicts) if outcome.anchor_table else 0,
    }


def unsupported_summary(doc_type: DocType) -> dict[str, Any]:
    return {
        "status": UNSUPPORTED_STATUS,
        "doc_type": doc_type.value,
        "candidates": 0,
        "reason": "No reader exists for this document type",
    }
