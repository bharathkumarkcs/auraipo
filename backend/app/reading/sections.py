"""Section indexer (Annex D.1): where each SEBI chapter starts and ends, skipping contents pages.

A chapter starts at the first page after the table of contents whose heading, among the first five
non-empty lines (a title may wrap over two), equals the chapter title or one of its synonyms
(whole line, case-insensitive).
Later pages with the same running head do not restart it. Page indexes are 0-based.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from app.reading.labels import (
    HEADING_LINES,
    find_toc_pages,
    normalise_heading,
    parse_toc,
)

DEFAULT_CHAPTERS = Path(__file__).resolve().parents[3] / "fields" / "chapters.yaml"
_CONTD = re.compile(r"\s*\((?:contd\.?|continued)\)\s*$", re.IGNORECASE)


class Chapter(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    title: str
    synonyms: tuple[str, ...] = ()


class SectionSpan(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    title: str
    start_page: int
    end_page: int
    verified: bool = False  # heading page agrees with the contents page


class SectionIndex(BaseModel):
    model_config = ConfigDict(frozen=True)

    spans: list[SectionSpan]

    def section_of(self, page: int) -> str | None:
        for span in self.spans:
            if span.start_page <= page <= span.end_page:
                return span.code
        return None


def load_chapters(path: Path | None = None) -> list[Chapter]:
    raw = yaml.safe_load((path or DEFAULT_CHAPTERS).read_text(encoding="utf-8")) or []
    return [
        Chapter(
            code=str(c["code"]),
            title=str(c["title"]),
            synonyms=tuple(str(s) for s in c.get("synonyms") or []),
        )
        for c in raw
    ]


def _heading_key(text: str) -> str:
    return normalise_heading(_CONTD.sub("", text.replace("’", "'")))


def _line_keys(text: str) -> list[str]:
    """Keys for the first lines of a page: each line, and each pair of lines (wrapped titles)."""
    lines = [ln for ln in text.splitlines() if ln.strip()][:HEADING_LINES]
    keys = [_heading_key(ln) for ln in lines]
    keys += [_heading_key(f"{a} {b}") for a, b in zip(lines, lines[1:], strict=False)]
    return keys


def _expected_pages(texts: Sequence[str], chapters: Sequence[Chapter]) -> dict[str, int]:
    """Printed page of each chapter in the table of contents, when the contents lists it."""
    toc = {
        _heading_key(e.title): e.printed_page
        for e in parse_toc([texts[i] for i in find_toc_pages(texts)])
    }
    expected: dict[str, int] = {}
    for chapter in chapters:
        for name in (chapter.title, *chapter.synonyms):
            page = toc.get(_heading_key(name))
            if page is not None:
                expected.setdefault(chapter.code, page)
    return expected


def index_sections(
    texts: Sequence[str],
    chapters: Sequence[Chapter],
    labels: Sequence[str | None] | None = None,
) -> SectionIndex:
    """With `labels` (printed page labels), a heading must sit on the page the contents promises."""
    skip = set(find_toc_pages(texts))
    lookup: dict[str, Chapter] = {}
    for chapter in chapters:
        for name in (chapter.title, *chapter.synonyms):
            lookup.setdefault(_heading_key(name), chapter)
    candidates: dict[str, list[int]] = {}
    for index, text in enumerate(texts):
        if index in skip:
            continue
        for code in dict.fromkeys(lookup[k].code for k in _line_keys(text) if k in lookup):
            candidates.setdefault(code, []).append(index)
    expected = _expected_pages(texts, chapters) if labels is not None else {}
    by_code = {c.code: c for c in chapters}
    starts: list[tuple[int, Chapter, bool]] = []
    for code, pages in candidates.items():
        want = expected.get(code)
        match = [
            p
            for p in pages
            if want is not None
            and labels is not None
            and labels[p] is not None
            and abs(int(labels[p] or 0) - want) <= 1
            and str(labels[p]).isdigit()
        ]
        if match:
            starts.append((match[0], by_code[code], True))
        else:
            starts.append((pages[0], by_code[code], False))
    starts.sort(key=lambda item: item[0])
    spans = []
    for pos, (start, chapter, verified) in enumerate(starts):
        end = starts[pos + 1][0] - 1 if pos + 1 < len(starts) else len(texts) - 1
        spans.append(
            SectionSpan(
                code=chapter.code,
                title=chapter.title,
                start_page=start,
                end_page=end,
                verified=verified,
            )
        )
    return SectionIndex(spans=spans)
