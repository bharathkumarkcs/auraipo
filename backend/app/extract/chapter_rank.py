"""Which chapter of an offer document should hold a fact (ranking only, never a filter).

A match inside the expected chapter ranks first. A match elsewhere stays a candidate, so a
document with an unusual layout still gives its fact; it just does not win over a better page.
"""

from __future__ import annotations

from app.reading.sections import SectionIndex

OUTSIDE_PENALTY = 10

# key prefix -> chapter codes (fields/chapters.yaml) that should print it
KEY_CHAPTERS: tuple[tuple[str, frozenset[str]], ...] = (
    ("objects.", frozenset({"OBJECTS_OF_ISSUE"})),
    ("cap.", frozenset({"CAPITAL_STRUCTURE"})),
    ("valuation.", frozenset({"BASIS_FOR_PRICE"})),
    ("val.", frozenset({"BASIS_FOR_PRICE"})),
)


def expected_chapters(key: str) -> frozenset[str]:
    for prefix, codes in KEY_CHAPTERS:
        if key.startswith(prefix):
            return codes
    return frozenset()


def chapter_penalty(key: str, page_index: int, sections: SectionIndex | None) -> int:
    """0 when the page is in an expected chapter, the key has none, or there is no index."""
    codes = expected_chapters(key)
    if not codes or sections is None or not sections.spans:
        return 0
    return 0 if sections.section_of(page_index) in codes else OUTSIDE_PENALTY
