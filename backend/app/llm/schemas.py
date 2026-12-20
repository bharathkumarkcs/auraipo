"""Response schemas from Annex J: J.2 fields, J.3 narrative, J.4 classifier, J.5 judge."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.trust.citation import Candidate
from app.trust.numbers import find_numbers

QUOTE_MAX = 300
CLAIM_TEXT_MAX = 240
MAX_CLAIMS = 10


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FieldItem(_Strict):
    field_key: str
    value_text: str | None
    quote: str | None = Field(max_length=QUOTE_MAX)
    page_marker: int | None
    unit_text: str | None = None
    period_text: str | None = None
    basis_text: str | None = None


class FieldExtraction(_Strict):
    items: list[FieldItem]


class NarrativeClaim(_Strict):
    text: str = Field(max_length=CLAIM_TEXT_MAX)
    quote: str = Field(max_length=QUOTE_MAX)
    page_marker: int
    category: str


class NarrativeClaims(_Strict):
    claims: list[NarrativeClaim] = Field(max_length=MAX_CLAIMS)


class DocClassification(_Strict):
    doc_type: str
    evidence: str = Field(max_length=QUOTE_MAX)


class JudgeVerdict(_Strict):
    supported: bool
    missing: str = ""


class SentenceOut(_Strict):
    text: str


def to_candidates(extraction: FieldExtraction, evidence_id: str) -> list[Candidate]:
    """AI output becomes candidates only. Nothing here accepts a value (BR-02)."""
    return [
        Candidate(evidence_id=evidence_id, **item.model_dump(exclude_none=False))
        for item in extraction.items
    ]


def claim_numbers_in_quote(claims: NarrativeClaims) -> str | None:
    """J.3: `text` may not contain a number that is not in `quote`. Returns an error or None."""
    for claim in claims.claims:
        quoted = {t.value * (t.scale or 1) for t in find_numbers(claim.quote)}
        for token in find_numbers(claim.text):
            if token.value * (token.scale or 1) not in quoted:
                return f"claim text has number {token.raw} that is not in its quote"
    return None
