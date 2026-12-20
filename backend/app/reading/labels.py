"""Printed page labels by voting (Annex D.2).

The table of contents gives (heading, printed page) pairs. Each heading found on a PDF page votes
for an offset (printed minus pdf index). The winning offset labels pages whose footer is missing
or wrong, but only when it is trusted (support >= 0.6). Otherwise the label is null and the UI
shows "PDF p.N". Page indexes are 0-based.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from app.reading.pdf import PageEdges

TRUST_SUPPORT = 0.6
TOC_SEARCH_PAGES = 25
MIN_TOC_ENTRIES = 4
HEADING_LINES = 5
FOOTER_TOLERANCE = 1
_LEADER = re.compile(r"^(.*?)[\s.]*\.{4,}\s*(\d{1,4})\s*$")
_ARABIC = re.compile(r"^\d{1,4}$")
_ROMAN = re.compile(r"^\(?[ivxlc]+\)?$", re.IGNORECASE)
_CONNECTOR = re.compile(r"(?:\band|\bof|\bthe|\bto|\bin|\bfor|\bor|,)\s*$", re.IGNORECASE)


class TocEntry(BaseModel):
    model_config = ConfigDict(frozen=True)

    title: str
    printed_page: int


class LabelResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    labels: list[str | None]
    offset: int
    support: float
    trusted: bool
    votes: int


def normalise_heading(text: str) -> str:
    return re.sub(r"[\s.:–—-]+$", "", " ".join(text.upper().split()))


def find_toc_pages(texts: Sequence[str]) -> list[int]:
    pages = []
    for index, text in enumerate(texts[:TOC_SEARCH_PAGES]):
        if sum(1 for ln in text.splitlines() if _LEADER.match(ln.strip())) >= MIN_TOC_ENTRIES:
            pages.append(index)
    return pages


def parse_toc(toc_texts: Sequence[str]) -> list[TocEntry]:
    entries: list[TocEntry] = []
    for text in toc_texts:
        pending = ""
        for raw in text.splitlines():
            line = raw.strip()
            match = _LEADER.match(line)
            if match:
                title = " ".join(f"{pending} {match.group(1)}".split())
                entries.append(TocEntry(title=title, printed_page=int(match.group(2))))
                pending = ""
            elif _CONNECTOR.search(line):
                pending = f"{pending} {line}".strip()
            else:
                pending = ""
    return entries


def footer_candidates(edges: PageEdges) -> list[str]:
    """Numbers and roman numerals standing alone on a line in the top or bottom 12% of the page."""
    found = []
    for line in [*edges.top.splitlines(), *edges.bottom.splitlines()]:
        token = line.strip()
        if _ARABIC.match(token) or (
            _ROMAN.match(token)
            and (len(token.strip("()")) >= 2 or token.strip("()").lower() in "iv")
        ):
            found.append(token)
    return found


def _first_lines(text: str) -> set[str]:
    lines = [ln for ln in text.splitlines() if ln.strip()][:HEADING_LINES]
    return {normalise_heading(ln) for ln in lines}


def _heading_pages(texts: Sequence[str], skip: set[int], titles: set[str]) -> dict[str, int]:
    found: dict[str, int] = {}
    for index, text in enumerate(texts):
        if index in skip:
            continue
        for line in _first_lines(text) & titles:
            found.setdefault(line, index)
    return found


def vote_labels(texts: Sequence[str], edges: Sequence[PageEdges]) -> LabelResult:
    toc_pages = find_toc_pages(texts)
    entries = parse_toc([texts[i] for i in toc_pages])
    wanted = {normalise_heading(e.title) for e in entries}
    pages = _heading_pages(texts, set(toc_pages), wanted)
    votes: Counter[int] = Counter()
    for entry in entries:
        index = pages.get(normalise_heading(entry.title))
        if index is not None:
            votes[entry.printed_page - index] += 1
    total = sum(votes.values())
    offset, best = votes.most_common(1)[0] if votes else (0, 0)
    support = best / total if total else 0.0
    trusted = support >= TRUST_SUPPORT and total > 0
    labels: list[str | None] = []
    first_arabic: int | None = None
    candidates = [footer_candidates(e) for e in edges]
    for index in range(len(texts)):
        label = _label_for(index, candidates[index], offset, trusted)
        if label is not None and _ARABIC.match(label):
            first_arabic = index if first_arabic is None else first_arabic
        labels.append(label)
    return LabelResult(
        labels=labels,
        offset=offset,
        support=round(support, 4),
        trusted=trusted,
        votes=total,
    )


def _label_for(index: int, candidates: list[str], offset: int, trusted: bool) -> str | None:
    arabic = [int(c) for c in candidates if _ARABIC.match(c)]
    if trusted:
        for n in arabic:
            if abs((n - index) - offset) <= FOOTER_TOLERANCE:
                return str(n)
        guess = index + offset
        roman = [c for c in candidates if _ROMAN.match(c)]
        if guess < 1:
            return roman[0].strip("()") if roman else None
        return str(guess)
    if arabic:
        return str(arabic[0])
    roman = [c for c in candidates if _ROMAN.match(c)]
    return roman[0].strip("()") if roman else None
