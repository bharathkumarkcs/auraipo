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
from app.outputs.note_sections import plan_sections
from app.reading.pdf import PdfFile
from app.vault.service import blob_root
from app.vault.store import BlobStore

_LOG = logging.getLogger(__name__)
OFFER_TYPES = ("RHP", "DRHP")
NARRATIVE_KEYS = ("risks", "strengths", "other_directors")


def narrative_claims(db: Session, deal_id: str) -> Mapping[str, Claim]:
    """Claims for the narrative keys, or an empty mapping when the offer document cannot be read."""
    document = db.scalars(
        select(Document)
        .where(Document.deal_id == deal_id, Document.doc_type.in_(OFFER_TYPES))
        .order_by(Document.doc_type.desc())
    ).first()
    if document is None:
        return {}
    try:
        path = BlobStore(blob_root()).path_for(document.sha256)
        with PdfFile(path) as pdf:
            pages = list(pdf.all_text())
    except (OSError, ValueError, RuntimeError):
        _LOG.warning("Offer document could not be read for the note narrative", exc_info=True)
        return {}
    plan = plan_sections([], pages, [], file_name=document.filename)
    return {key: claim for key, claim in plan.claims.items() if key in NARRATIVE_KEYS}
