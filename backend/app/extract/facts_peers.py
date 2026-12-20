"""Named peer P/E from the peer comparison table, read by position (P3.2, generic).

Only the table's structure is used: a header row holding "P/E" and a "Name"/"Company" cell, the
figures printed under the "P/E" header, and the company name made of the words printed to the
left of the first data column on the same row (wrapped name lines sit just above the figures).
No company name or value is known in advance. A printed [●] gives NOT_DISCLOSED; "NA" (not
applicable, for example the issuer's own row) is skipped. Summary rows (Highest, Lowest, Average,
Median) belong to the summary rule and are skipped here.
The P/E column is as wide as its heading, including heading words stacked under it ("P/E" over
"ratio"); a figure belongs to it only when the figure's centre lies inside that width, so a
neighbouring face value or closing price column is not read as P/E. The "Name"/"Company" heading
must start its line and sit left of the P/E heading, so a "Company" in running text is ignored.
Names: when the name column has lines ending in a company suffix ("Limited", "Ltd."), a name runs
up to such a line, or up to a label line such as "Listed peers"; each name goes to the figure row
printed within it (names printed above, centred on, or below their figures all work). A name
holding two figure rows is split at the second row; a name with no figure row (the issuer, whose
P/E is not a number) is dropped. Without any suffix the older rule is used: figures on the last
line of the name, or on the first line when the name wraps below.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.extract.facts_common import BLANK, FOUND, NOT_DISCLOSED, Fact, fact_unit
from app.reading.types import Word

_PE_HEAD = re.compile(r"^P\s*/\s*E\W*$")
_NAME_HEAD = re.compile(r"^(?:Name|Company)\b", re.I)
_NUMBER = re.compile(r"^\d(?:[\d,]*\d)?(?:\.\d+)?$")  # never ends in a comma ("31,")
_CELL = re.compile(r"^(?:\d(?:[\d,]*\d)?(?:\.\d+)?|NA|N/A|\[●\]|-)$")
_YEAR = re.compile(r"^(?:19|20)\d\d$")  # a year in a heading or note, never a P/E figure
_BASIS = re.compile(r"^(?:Consolidated|Standalone)$", re.I)
_FOOTER = re.compile(r"^(?:Sources?|Notes?)\b\W*", re.I)
_SUMMARY = {"highest", "lowest", "average", "median", "mean"}
_LINE_TOL = Decimal("2.5")  # points: words on one printed line
_COLUMN_TOL = Decimal(15)  # points: a figure belongs to a header column when its box is this close
_HEADER_REACH = Decimal(60)  # points above the P/E header where the "Name" cell may sit
_MIN_ROWS = 2
_EDGE_TOL = Decimal(2)  # points: name lines share one left edge
_GAP_FACTOR = Decimal("1.8")  # a gap this many line pitches ends the table
_CENTRE_TOL = Decimal(6)  # points: a figure's centre may sit this far outside the heading width
_JOIN_GAP = Decimal(6)  # points: words on one heading line this close form one heading
_SUFFIX = re.compile(r"\b(?:Limited|Ltd\.?|LLP|PLC|Inc\.?)[#*^†\d()]*$", re.I)
_LABEL = re.compile(r"\bpeers?\b", re.I)
_SPLIT_WORD_STOP = {"and", "of", "the", "for", "in", "&"}
_MAX_SPLIT_PART = 3  # letters: a lower-case line start this short continues the word above


@dataclass(frozen=True)
class _W:
    """A word with Decimal geometry (points): no binary float in this package."""

    text: str
    x0: Decimal
    x1: Decimal
    top: Decimal
    bottom: Decimal


def _decimal_words(words: Sequence[Word]) -> list[_W]:
    return [
        _W(
            w.text,
            Decimal(str(w.x0)),
            Decimal(str(w.x1)),
            Decimal(str(w.top)),
            Decimal(str(w.bottom)),
        )
        for w in words
    ]


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


def _in_column(word: _W, head: _W) -> bool:
    return word.x1 >= head.x0 - _COLUMN_TOL and word.x0 <= head.x1 + _COLUMN_TOL


def _same_line(a: _W, b: _W) -> bool:
    return abs(a.top - b.top) <= _LINE_TOL


def _starts_line(words: Sequence[_W], word: _W) -> bool:
    return not any(_same_line(x, word) and x.x1 <= word.x0 for x in words if x is not word)


def _has_name_header(words: Sequence[_W], head: _W) -> bool:
    return any(
        _NAME_HEAD.match(x.text)
        and head.top - _HEADER_REACH <= x.top <= head.bottom
        and x.x1 < head.x0
        and _starts_line(words, x)
        for x in words
    )


def _heading_span(words: Sequence[_W], head: _W, first_row: Decimal) -> tuple[Decimal, Decimal]:
    """Width of the P/E heading: the heading plus the heading words that overlap it, stacked under
    it down to the first figure row, or that touch it on the same printed line ("P/E" "ratio").
    """
    block = [x for x in words if head.top - _LINE_TOL <= x.top < first_row - _LINE_TOL]
    members = [head]
    lo, hi = head.x0, head.x1
    changed = True
    while changed:
        changed = False
        for word in block:
            if word in members:
                continue
            overlaps = word.x1 >= lo and word.x0 <= hi
            touches = any(_same_line(m, word) for m in members) and (
                Decimal(0) <= word.x0 - hi <= _JOIN_GAP or Decimal(0) <= lo - word.x1 <= _JOIN_GAP
            )
            if overlaps or touches:
                members.append(word)
                lo, hi = min(lo, word.x0), max(hi, word.x1)
                changed = True
    return lo, hi


def _figures(words: Sequence[_W], head: _W) -> list[_W]:
    loose = sorted(
        (
            x
            for x in words
            if x.top > head.bottom
            and _in_column(x, head)
            and _CELL.match(x.text)
            and not _YEAR.match(x.text)
        ),
        key=lambda x: x.top,
    )
    if not loose:
        return []
    lo, hi = _heading_span(words, head, loose[0].top)
    return [x for x in loose if lo - _CENTRE_TOL <= (x.x0 + x.x1) / 2 <= hi + _CENTRE_TOL]


def _split_x(words: Sequence[_W], cells: Sequence[_W]) -> Decimal:
    """Left edge of the first data column: the first figure or basis word on any figure's line."""
    edges = []
    for cell in cells:
        line = sorted((x for x in words if abs(x.top - cell.top) <= _LINE_TOL), key=lambda x: x.x0)
        edges += [x.x0 for x in line if _CELL.match(x.text) or _BASIS.match(x.text)][:1]
    # the basis column ("Consolidated") also bounds the names when it sits on a name line
    top, bottom = cells[0].top - _HEADER_REACH, cells[-1].bottom + _HEADER_REACH
    edges += [
        x.x0
        for x in words
        if _BASIS.match(x.text) and top <= x.top <= bottom and not _starts_line(words, x)
    ]
    return min(edges)


def _name_lines(
    words: Sequence[_W], split: Decimal, lower: Decimal
) -> list[tuple[Decimal, str, Decimal]]:
    """Printed lines of the name column below the header: (top, text, left edge)."""
    cand = sorted((x for x in words if x.x0 < split - 1 and x.top > lower), key=lambda x: x.top)
    lines: list[list[_W]] = []
    for word in cand:
        if lines and abs(word.top - lines[-1][0].top) <= _LINE_TOL:
            lines[-1].append(word)
        else:
            lines.append([word])
    out = []
    for line in lines:
        line.sort(key=lambda x: x.x0)
        if _FOOTER.match(line[0].text):
            break  # "Source:" / "Notes:" end the table
        out.append((line[0].top, " ".join(x.text for x in line), line[0].x0))
    return out


def _aligned(
    lines: list[tuple[Decimal, str, Decimal]], last_figures: Decimal
) -> list[tuple[Decimal, str, Decimal]]:
    """Keep the lines that share the column's left edge: the most common edge among the lines
    up to the last figure row (text after the table cannot decide it)."""
    edges = [int(x[2].to_integral_value()) for x in lines if x[0] <= last_figures + _LINE_TOL]
    if not edges:
        return []
    edge = max(set(edges), key=edges.count)
    return [x for x in lines if abs(x[2] - edge) <= _EDGE_TOL]


def _contiguous(
    lines: list[tuple[Decimal, str, Decimal]], baselines: Sequence[Decimal]
) -> list[tuple[Decimal, str, Decimal]]:
    """Drop lines after the last figure row once the vertical gap exceeds the row pitch."""
    tops = [x[0] for x in lines]
    pitch = sorted(b - a for a, b in zip(tops, tops[1:], strict=False))
    limit = _GAP_FACTOR * (pitch[len(pitch) // 2] if pitch else Decimal(0))
    kept, prev = [], None
    for line in lines:
        if prev is not None and line[0] > baselines[-1] and line[0] - prev > limit:
            break
        kept.append(line)
        prev = line[0]
    return kept


def _join_lines(parts: Sequence[str]) -> str:
    """Join name lines; a short lower-case start continues the word above ("Pharmaceutica" "ls")."""
    out = ""
    for part in parts:
        first = part.split(" ", 1)[0]
        glue = (
            out
            and first.isalpha()
            and first.islower()
            and len(first) <= _MAX_SPLIT_PART
            and first not in _SPLIT_WORD_STOP
            and out[-1].isalpha()
        )
        out = f"{out}{part}" if glue else f"{out} {part}".strip()
    return out


def _blocks(
    lines: Sequence[tuple[Decimal, str, Decimal]],
) -> list[list[tuple[Decimal, str]]]:
    """Name blocks: a block ends at a line with a company suffix or before a label line."""
    blocks: list[list[tuple[Decimal, str]]] = []
    current: list[tuple[Decimal, str]] = []
    for top, text, _ in lines:
        if _LABEL.search(text):
            if current:
                blocks.append(current)
            current = []
            continue
        current.append((top, text))
        if _SUFFIX.search(text):
            blocks.append(current)
            current = []
    if current:
        blocks.append(current)
    return blocks


def _owned_by_blocks(
    lines: Sequence[tuple[Decimal, str, Decimal]], base: Sequence[Decimal]
) -> list[list[str]]:
    owned: list[list[str]] = [[] for _ in base]
    for block in _blocks(lines):
        lo, hi = block[0][0] - _LINE_TOL, block[-1][0] + _LINE_TOL
        rows = [i for i, b in enumerate(base) if lo <= b <= hi]
        if not rows:
            continue
        for top, text in block:
            later = [i for i in rows if base[i] <= top + _LINE_TOL]
            owned[later[-1] if later else rows[0]].append(text)
    return owned


def _rows(words: Sequence[_W], head: _W) -> list[tuple[str, _W]]:
    cells = _figures(words, head)
    if len(cells) < _MIN_ROWS:
        return []
    split = _split_x(words, cells)
    base = [c.top for c in cells]
    header_bottom = max(
        (x.bottom for x in words if x.x0 >= split - 1 and x.top < base[0] - _LINE_TOL),
        default=head.bottom,
    )
    lines = _contiguous(_aligned(_name_lines(words, split, header_bottom - 1), base[-1]), base)
    if any(_SUFFIX.search(text) for _, text, _ in lines):
        owned_blocks = _owned_by_blocks(lines, base)
        return [(_join_lines(parts), cell) for parts, cell in zip(owned_blocks, cells, strict=True)]
    # Name wrapped above its figures (figures on the last line) or below (figures on the first).
    above_first = any(x[0] < base[0] - _LINE_TOL for x in lines)
    below_last = any(x[0] > base[-1] + _LINE_TOL for x in lines)
    figures_first = below_last and not above_first
    owned: list[list[str]] = [[] for _ in cells]
    for top, text, _ in lines:
        if figures_first:
            owner = max((i for i, b in enumerate(base) if b <= top + _LINE_TOL), default=None)
        else:
            owner = next((i for i, b in enumerate(base) if top <= b + _LINE_TOL), None)
        if owner is not None:
            owned[owner].append(text)
    return [(" ".join(parts), cell) for parts, cell in zip(owned, cells, strict=True)]


def peer_pe_facts(positioned: Sequence[Word], page_index: int) -> list[Fact]:
    """Peer P/E facts of one page's peer table; empty when the page has no such table."""
    words = _decimal_words(positioned)
    for head in (x for x in words if _PE_HEAD.match(x.text)):
        if not _has_name_header(words, head):
            continue
        facts: list[Fact] = []
        for name, cell in _rows(words, head):
            slug = _slug(name)
            if not slug or slug in _SUMMARY or cell.text in {"NA", "N/A", "-"}:
                continue
            blank = cell.text == BLANK
            if not blank and not _NUMBER.match(cell.text):
                continue
            key = f"peer.{slug}.pe"
            status = NOT_DISCLOSED if blank else FOUND
            facts.append(
                Fact(
                    key,
                    None if blank else cell.text,
                    page_index,
                    f"{name} {cell.text}",
                    status,
                    unit=fact_unit(key, status),
                )
            )
        if facts:
            return facts
    return []
