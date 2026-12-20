"""Source traceability: every found value must point at a page that really holds its excerpt.

A candidate is traced when its page exists in the document and either its excerpt (the line the
value was read from) appears on that page, ignoring case and spacing, or every word and number
of the excerpt is on that page (stacked table columns break the line order). A NIL value (for
example "no fresh issue") is stated by the rule that matched on that page, so it needs only the
page to exist. Candidates that are not
material (printed blank, not disclosed) are not counted. Cell level is measured separately:
a candidate with a box also has a cell location.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.reading.pipeline import FOUND, NIL, ExtractedCandidate

CAPPED_EXCERPT = 100
_SPACES = re.compile(r"\s+")
_MATERIAL = frozenset({FOUND, NIL})
_TOKEN = re.compile(r"[a-z0-9][a-z0-9.,%]*")


class TraceReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    material: int
    traced: int
    untraced: tuple[str, ...]
    with_cell: int

    @property
    def rate(self) -> Decimal | None:
        return Decimal(self.traced) / Decimal(self.material) if self.material else None

    @property
    def cell_rate(self) -> Decimal | None:
        return Decimal(self.with_cell) / Decimal(self.material) if self.material else None


def _norm(text: str) -> str:
    return _SPACES.sub(" ", text).strip().lower()


def _tokens(text: str) -> set[str]:
    return {t.rstrip(".,") for t in _TOKEN.findall(text.lower())}


CALCULATED_PREFIX = "calculated, for review:"


def _components_on_page(excerpt: str, page_text: str, page_norm: str) -> bool:
    """A calculated total quotes its printed components joined by ' + '; each must be on page."""
    parts = [p.strip() for p in excerpt[len(CALCULATED_PREFIX) :].split(" + ") if p.strip()]
    return bool(parts) and all(
        _norm(p) in page_norm or _tokens(p) <= _tokens(page_text) for p in parts
    )


def _is_on_page(candidate: ExtractedCandidate, page_text: str, page_norm: str) -> bool:
    if candidate.status == NIL:
        return True
    if _norm(candidate.excerpt) in page_norm:
        return True
    if candidate.excerpt.startswith(CALCULATED_PREFIX):
        return _components_on_page(candidate.excerpt, page_text, page_norm)
    excerpt = candidate.excerpt
    if len(excerpt) >= CAPPED_EXCERPT:  # a stored excerpt is cut at a fixed length, mid-word
        excerpt = excerpt.rsplit(None, 1)[0]
    excerpt_tokens = _tokens(excerpt)
    return bool(excerpt_tokens) and excerpt_tokens <= _tokens(page_text)


def measure_traceability(
    candidates: Sequence[ExtractedCandidate], page_texts: Sequence[str]
) -> TraceReport:
    normalised: dict[int, str] = {}
    material = traced = with_cell = 0
    untraced: list[str] = []
    for c in candidates:
        if c.status not in _MATERIAL:
            continue
        material += 1
        if c.box is not None:
            with_cell += 1
        if not 0 <= c.page_index0 < len(page_texts) or not c.excerpt.strip():
            untraced.append(c.field_key)
            continue
        page = normalised.setdefault(c.page_index0, _norm(page_texts[c.page_index0]))
        if _is_on_page(c, page_texts[c.page_index0], page):
            traced += 1
        else:
            untraced.append(c.field_key)
    return TraceReport(
        material=material, traced=traced, untraced=tuple(untraced), with_cell=with_cell
    )
