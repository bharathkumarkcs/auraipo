"""Cited narrative lines for the note (risks, strengths, other directors) read from the stored RHP.

The lines are headings found by layout rules, each with a quote that is checked on its page. No
model writes them. When the stored offer document is missing or unreadable the note simply has no
such lines and the sections stay blank for the reviewer.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.documents import Document
from app.outputs.note import Claim
from app.outputs.note_sections import _risk_headings as risk_headings
from app.outputs.note_sections import plan_sections
from app.reading.pdf import PdfFile
from app.vault.service import blob_root
from app.vault.store import BlobStore

_LOG = logging.getLogger(__name__)
OFFER_TYPES = ("RHP", "DRHP")
NARRATIVE_KEYS = ("risks", "strengths", "other_directors")


def _offer_pages(db: Session, deal_id: str) -> tuple[str, list[str]] | None:
    """The stored offer document's file name and page texts, or None when it cannot be read."""
    document = db.scalars(
        select(Document)
        .where(Document.deal_id == deal_id, Document.doc_type.in_(OFFER_TYPES))
        .order_by(Document.doc_type.desc())
    ).first()
    if document is None:
        return None
    try:
        path = BlobStore(blob_root()).path_for(document.sha256)
        with PdfFile(path) as pdf:
            return document.filename, list(pdf.all_text())
    except (OSError, ValueError, RuntimeError):
        _LOG.warning("Offer document could not be read for the note narrative", exc_info=True)
        return None


def narrative_claims(db: Session, deal_id: str) -> Mapping[str, Claim]:
    """Claims for the narrative keys, or an empty mapping when the offer document cannot be read."""
    read = _offer_pages(db, deal_id)
    if read is None:
        return {}
    file_name, pages = read
    plan = plan_sections([], pages, [], file_name=file_name)
    return {key: claim for key, claim in plan.claims.items() if key in NARRATIVE_KEYS}


def _between(pages: list[str], start: str, end: str, limit: int) -> str:
    """Text from the first line equal to `start` up to the next line equal to `end`."""
    lines = [line for page in pages for line in page.split("\n")]
    try:
        first = next(i for i, line in enumerate(lines) if line.strip() == start)
    except StopIteration:
        return ""
    taken: list[str] = []
    for line in lines[first + 1 :]:
        if line.strip() == end:
            break
        taken.append(line.strip())
        if sum(len(t) for t in taken) > limit:
            break
    return " ".join(t for t in taken if t)[:limit]


def narrative_excerpts(db: Session, deal_id: str, limit: int = 7000) -> dict[str, str]:
    """Offer-document text for AI wording: the strengths section and the risk-factor headings."""
    read = _offer_pages(db, deal_id)
    if read is None:
        return {}
    _, pages = read
    risks = "\n".join(heading for _, _, heading in risk_headings(pages)[:30])
    return {
        "strengths": _between(pages, "OUR STRENGTHS", "OUR STRATEGIES", limit),
        "risks": risks[:limit],
        "strategies": _between(pages, "OUR STRATEGIES", "\x00", limit // 2),
    }
