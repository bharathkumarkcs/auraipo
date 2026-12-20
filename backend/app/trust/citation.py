"""Citation verifier (Spec 11.1, 11.2). Code, not the model, decides what is cited.

For every AI-proposed value: (1) the evidence id is one the model was given, (2) the cited page
is inside the chunk range, (3) the quote occurs on that page, (4) the value occurs inside the quote.
Any failure drops the candidate with a reason code. A missing value stays "Not available".
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.trust.numbers import find_numbers, scale_in


class FailureReason(StrEnum):
    QUOTE_NOT_ON_PAGE = "QUOTE_NOT_ON_PAGE"
    VALUE_NOT_IN_QUOTE = "VALUE_NOT_IN_QUOTE"
    UNKNOWN_EVIDENCE_ID = "UNKNOWN_EVIDENCE_ID"
    PAGE_OUT_OF_RANGE = "PAGE_OUT_OF_RANGE"
    NOT_AVAILABLE = "NOT_AVAILABLE"


class EvidenceChunk(BaseModel):
    """A piece of the document the model was actually given."""

    model_config = ConfigDict(frozen=True)

    evidence_id: str
    page_start: int
    page_end: int
    pages: Mapping[int, str]


class Candidate(BaseModel):
    """An AI-proposed value. It is a candidate only; nothing here accepts it."""

    model_config = ConfigDict(frozen=True)

    field_key: str
    value_text: str | None
    quote: str | None
    page_marker: int | None
    evidence_id: str
    unit_text: str | None = None
    period_text: str | None = None
    basis_text: str | None = None


class Verdict(BaseModel):
    model_config = ConfigDict(frozen=True)

    ok: bool
    reason: FailureReason | None = None
    missing_context: tuple[str, ...] = ()  # unit / period / basis a reviewer must supply


_QUOTE_MAP = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
        "–": "-",
        "—": "-",
        "−": "-",
        " ": " ",
    }
)
_INVISIBLE = re.compile("[​‌‍⁠﻿­]")
_SPACE = re.compile(r"\s+")
_PUNCT_SPACE = re.compile(r"\s*([.,;:()%/\-'\"])\s*")


def normalise(text: str) -> str:
    """Whitespace and punctuation normalisation only. Case and digits are never touched."""
    text = unicodedata.normalize("NFKC", text).translate(_QUOTE_MAP)
    text = _INVISIBLE.sub("", text)
    text = _SPACE.sub(" ", text).strip()
    return _PUNCT_SPACE.sub(r"\1", text)


def quote_on_page(quote: str, page_text: str) -> bool:
    """Whole-quote containment after normalisation. No prefix or fuzzy matching."""
    wanted = normalise(quote)
    return bool(wanted) and wanted in normalise(page_text)


def value_in_quote(value_text: str, unit_text: str | None, quote: str) -> bool:
    """The value itself, as a Decimal with unit and scale, must occur inside the quote."""
    wanted = find_numbers(value_text)
    if not wanted:
        return normalise(value_text) in normalise(quote)  # non-numeric value: text containment
    value = wanted[0]
    value_scale = value.scale or scale_in(unit_text or "") or Decimal(1)
    percent = value.is_percent or "%" in (unit_text or "")
    quote_default_scale = scale_in(quote) or value_scale
    for token in find_numbers(quote):
        if percent and not token.is_percent:
            continue
        token_scale = token.scale or quote_default_scale
        if value.value * value_scale == token.value * token_scale:
            return True
    return False


def verify_candidate(
    candidate: Candidate,
    chunks: Mapping[str, EvidenceChunk],
    required_context: Iterable[str] = ("unit",),
) -> Verdict:
    if candidate.value_text is None or not candidate.value_text.strip():
        return Verdict(ok=False, reason=FailureReason.NOT_AVAILABLE)
    chunk = chunks.get(candidate.evidence_id)
    if chunk is None:
        return Verdict(ok=False, reason=FailureReason.UNKNOWN_EVIDENCE_ID)
    page = candidate.page_marker
    if page is None or not chunk.page_start <= page <= chunk.page_end:
        return Verdict(ok=False, reason=FailureReason.PAGE_OUT_OF_RANGE)
    quote = candidate.quote or ""
    if not quote_on_page(quote, chunk.pages.get(page, "")):
        return Verdict(ok=False, reason=FailureReason.QUOTE_NOT_ON_PAGE)
    if not value_in_quote(candidate.value_text, candidate.unit_text, quote):
        return Verdict(ok=False, reason=FailureReason.VALUE_NOT_IN_QUOTE)
    return Verdict(ok=True, missing_context=_missing_context(candidate, required_context))


def _missing_context(candidate: Candidate, required: Iterable[str]) -> tuple[str, ...]:
    """11.2: no default unit, period or basis is ever invented."""
    values = {
        "unit": candidate.unit_text,
        "period": candidate.period_text,
        "basis": candidate.basis_text,
    }
    return tuple(name for name in required if not (values.get(name) or "").strip())


def verify_all(
    candidates: Sequence[Candidate],
    chunks: Mapping[str, EvidenceChunk],
    required_context: Iterable[str] = ("unit",),
) -> tuple[list[Candidate], list[tuple[Candidate, FailureReason]]]:
    """Split into candidates that passed and (candidate, reason) pairs that were dropped."""
    required = tuple(required_context)
    kept: list[Candidate] = []
    dropped: list[tuple[Candidate, FailureReason]] = []
    for candidate in candidates:
        verdict = verify_candidate(candidate, chunks, required)
        if verdict.ok and verdict.reason is None:
            kept.append(candidate)
        elif verdict.reason is not None:
            dropped.append((candidate, verdict.reason))
    return kept, dropped
