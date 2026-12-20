"""Table reconstruction, Reader A (Annex D.4). Works on word boxes only; no PDF library here.

Steps: rejoin fragments; group lines; split the page into table segments; infer columns from the
right edges of numbers; build rows (wrapped labels, values split over two lines); map header text
to periods; detect unit and scope; keep a row only when its value count equals the period count.
"""

from __future__ import annotations

import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from app.reading.numbers import ParsedNumber, parse_number
from app.reading.ocr import load_ocr_line_threshold
from app.reading.periods import distinct_dates, parse_period
from app.reading.types import Box, Column, Flag, PeriodKind, Row, Table, Word
from app.reading.units import detect_unit
from app.reading.words import group_lines, merge_fragments

COLUMN_TOL = 1.5  # of the median character width (D.4 step 3)
DASH_TOL = 3.0
PHRASE_GAP = 2.5
MIN_STRONG_LINES = 3
MAX_HEADER_PITCHES = 7.0
CAPTION_LINES = 8
SEGMENT_GAP_PITCHES = 5.0
CONTINUATION_PITCHES = 1.8
NUMBER_HALF_WIDTH = 4.0  # character widths: half of a printed amount such as 1,234.56
_YEAR_TOKEN = re.compile(r"^(?:19|20)\d{2}\*?$")
_NOTE_INT = re.compile(r"^\d{1,3}$")
# A note reference: "18", "3.1", "5.3A", "20(a)", "12A", "13,14", "11,12B".
_NOTE_REF = re.compile(r"^\d{1,3}(?:\.\d{1,2})*[A-Za-z]?(?:\([a-z]\))?(?:,\d{1,3}[A-Za-z]?)*$")
_BRACKET_INDEX = re.compile(r"^\(\d{1,2}\)$")  # "(1)": a sub-total reference, not an amount
NOTE_SPAN_PAD = 2.0  # character widths around the "Note" header word
_CONNECTORS = (
    "and",
    "of",
    "to",
    "or",
    "the",
    "for",
    "on",
    "in",
    "from",
    "with",
    ",",
    "/",
    "(",
)
_DASHES = {"-", "–", "—", "−"}


def _ends_open(text: str) -> bool:
    """The label stops on a connector word ("from", "of", "in"), a comma, slash, bracket or
    hyphen.
    """
    words = text.rstrip().lower().split()
    if not words:
        return False
    last = words[-1]
    return last in _CONNECTORS or last.endswith((",", "/", "(", "-"))


_SCOPES = (
    ("restated_consolidated", re.compile(r"restated\s+consolidated", re.I)),
    ("restated_standalone", re.compile(r"restated\s+standalone", re.I)),
)


@dataclass
class _Tok:
    word: Word
    number: ParsedNumber | None
    is_year: bool
    is_dash: bool


@dataclass
class _Line:
    words: list[Word]
    toks: list[_Tok]

    @property
    def top(self) -> float:
        return min(w.top for w in self.words)

    @property
    def bottom(self) -> float:
        return max(w.bottom for w in self.words)

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)

    @property
    def n_numbers(self) -> int:
        return sum(
            1
            for t in self.toks
            if t.number is not None and not t.is_year and t.number.value is not None
        )

    @property
    def n_cells(self) -> int:
        """Numbers plus dash cells; dashes count only on a line that has a number."""
        numbers = self.n_numbers
        return numbers + sum(1 for t in self.toks if t.is_dash) if numbers else 0

    @property
    def n_years(self) -> int:
        return sum(1 for t in self.toks if t.is_year)


@dataclass
class _Draft:
    label: list[str]
    cells: dict[int, _Tok] = field(default_factory=dict)
    note: str | None = None
    top: float = 0.0
    bottom: float = 0.0
    x0: float = 1e9
    x1: float = 0.0
    section_heading: str | None = None
    ocr_confs: list[Decimal] = field(default_factory=list)


_MONTH_NAMES = frozenset(
    [
        "january",
        "february",
        "march",
        "april",
        "may",
        "june",
        "july",
        "august",
        "september",
        "october",
        "november",
        "december",
        "jan",
        "feb",
        "mar",
        "apr",
        "jun",
        "jul",
        "aug",
        "sep",
        "sept",
        "oct",
        "nov",
        "dec",
    ]
)
_DATE_LEAD_IN = frozenset({"ended", "ending", "on", "at", "dated", "as"})
_DAY_TOKEN = re.compile(r"^\d{1,2}(?:st|nd|rd|th)?,?$")


def _is_date_day(words: list[Word], pos: int) -> bool:
    """A day number inside a printed date ("31 March 2026", "March 31, 2026"), not an amount."""
    if not _DAY_TOKEN.match(words[pos].text):
        return False
    after = words[pos + 1].text.lower().strip(".,") if pos + 1 < len(words) else ""
    before = words[pos - 1].text.lower().strip(".,") if pos else ""
    if before in _DATE_LEAD_IN and int(re.sub(r"\D", "", words[pos].text)) <= 31:
        return True  # "ended 31" / "as at 30": the month is on the next header line
    if before in _MONTH_NAMES and int(re.sub(r"\D", "", words[pos].text)) <= 31:
        # "March 31" ending the line: the year is on the next header line
        return pos + 1 == len(words) or bool(_YEAR_TOKEN.match(words[pos + 1].text))
    return after in _MONTH_NAMES


def _make_line(words: list[Word]) -> _Line:
    toks = []
    for pos, w in enumerate(words):
        number = parse_number(w.text)
        is_year = bool(_YEAR_TOKEN.match(w.text)) or _is_date_day(words, pos)
        is_dash = w.text in _DASHES
        toks.append(_Tok(w, number if not is_dash else None, is_year, is_dash))
    return _Line(words, toks)


def _cluster(values: Sequence[float], tol: float) -> list[list[float]]:
    groups: list[list[float]] = []
    for v in sorted(values):
        if groups and v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return groups


def _segments(lines: list[_Line], pitch: float) -> list[tuple[int, int]]:
    """(start, end) line ranges, one per table, split at a big gap or a new year header."""
    strong = [i for i, ln in enumerate(lines) if ln.n_cells >= 2]
    if not strong:
        return []
    marks = [i for i, ln in enumerate(lines) if ln.n_years >= 2 and ln.n_numbers == 0]
    segments: list[list[int]] = [[strong[0]]]
    for prev, cur in zip(strong, strong[1:], strict=False):
        gap = lines[cur].top - lines[prev].bottom
        new_header = any(prev < m < cur for m in marks)
        if gap > SEGMENT_GAP_PITCHES * pitch or new_header:
            segments.append([cur])
        else:
            segments[-1].append(cur)
    return [(s[0], s[-1]) for s in segments if len(s) >= MIN_STRONG_LINES]


@dataclass
class _Cols:
    edges: list[float]
    period: list[int]  # indices into edges that are period columns
    note: int | None
    note_span: tuple[float, float] | None = None  # x range of a "Note" column set aside


def _in_span(word: Word, span: tuple[float, float] | None) -> bool:
    return span is not None and span[0] <= (word.x0 + word.x1) / 2 <= span[1]


def _note_span(
    lines: list[_Line], strong: list[int], cw: float, header_words: list[Word]
) -> tuple[float, float] | None:
    """The x range under a "Note"/"Notes"/"Note No." header that holds note references."""
    hdr = [w for w in header_words if w.text.lower().startswith("note")]
    if not hdr:
        return None
    first = hdr[0]
    near = [w for w in header_words if w.top == first.top and 0 <= w.x0 - first.x1 <= 2 * cw]
    right = max([first.x1, *(w.x1 for w in near)])
    span = (first.x0 - NOTE_SPAN_PAD * cw, right + NOTE_SPAN_PAD * cw)
    # Only tokens with a digit count: label words or "&" that reach the column are not refs.
    refs = [
        t.word.text
        for i in strong
        for t in lines[i].toks
        if _in_span(t.word, span) and any(ch.isdigit() for ch in t.word.text)
    ]
    if len(refs) >= MIN_STRONG_LINES and all(_NOTE_REF.match(text) for text in refs):
        return span
    return None


def _n_amounts(line: _Line) -> int:
    """Numbers on a line other than years, "(1)" references and a leading item number."""
    count = 0
    for pos, t in enumerate(line.toks):
        if t.number is None or t.is_year or t.number.value is None:
            continue
        text = t.word.text
        if _BRACKET_INDEX.match(text) or (pos == 0 and len(text) <= 2 and text.isdigit()):
            continue
        following = line.toks[pos + 1].word.text if pos + 1 < len(line.toks) else ""
        if len(text) <= 2 and text.isdigit() and _DURATION.match(following):
            continue  # "3 months period ended": a header phrase, not an amount
        count += 1
    return count


_DURATION = re.compile(r"^(?:months?|years?|quarters?|weeks?|days?)\b", re.I)


def _label_start(lines: list[_Line], strong: list[int]) -> float:
    starts = [
        next(
            (t.word.x0 for t in lines[i].toks if t.number is None and not t.is_dash),
            None,
        )
        for i in strong
    ]
    found = [s for s in starts if s is not None]
    return statistics.median(found) if found else 0.0


def _columns(
    lines: list[_Line], strong: list[int], cw: float, header_words: list[Word]
) -> _Cols | None:
    span = _note_span(lines, strong, cw, header_words)
    label_start = _label_start(lines, strong)
    pairs = [
        (t.word.x1, t.word.text)
        for i in strong
        for t in lines[i].toks
        if t.number is not None
        and not t.is_year
        and t.number.value is not None
        and not _in_span(t.word, span)
    ]
    clusters = [c for c in _cluster([x for x, _ in pairs], COLUMN_TOL * cw)]
    keep = []
    for c in clusters:
        texts = [t for x, t in pairs if c[0] <= x <= c[-1]]
        if len(c) < MIN_STRONG_LINES or statistics.median(c) < label_start:
            continue  # too few, or line enumerators printed left of the labels
        if all(_BRACKET_INDEX.match(t) for t in texts):
            continue  # "(1)", "(2)": sub-total references after the labels
        keep.append(c)
    if not keep:
        return None
    edges = [statistics.median(c) for c in keep]
    note: int | None = None
    notes_hdr = [w for w in header_words if w.text.lower().startswith("note")]
    for idx, cl in enumerate(keep):
        texts = [t for x, t in pairs if cl[0] <= x <= cl[-1]]
        if span is None and notes_hdr and all(_NOTE_INT.match(t) for t in texts) and idx == 0:
            note = idx
    period = [i for i in range(len(edges)) if i != note]
    return _Cols(edges, period, note, span)


def _nearest(edges: list[float], x: float) -> tuple[int, float]:
    idx = min(range(len(edges)), key=lambda i: abs(edges[i] - x))
    return idx, abs(edges[idx] - x)


def _build_drafts(
    lines: list[_Line],
    first: int,
    last: int,
    cols: _Cols,
    cw: float,
    pitch: float,
    initial_section: str | None = None,
) -> tuple[list[tuple[_Draft, list[str]]], list[Flag]]:
    drafts: list[tuple[_Draft, list[str]]] = []
    pending: list[str] = []
    active_section: str | None = initial_section
    last_draft: _Draft | None = None
    unlabelled_line = -1  # index of the line that gave last_draft its amounts with no label
    n_period = len(cols.period)
    flags: list[Flag] = []
    end = last
    while (
        end + 1 < len(lines)
        and lines[end + 1].top - lines[end].bottom <= CONTINUATION_PITCHES * pitch
    ):
        nxt = lines[end + 1]
        overlaps = nxt.top < lines[end].bottom  # a label printed just below its amounts
        if nxt.n_numbers == 0 and not nxt.n_years and (overlaps or nxt.words[0].text[:1].islower()):
            end += 1
        else:
            break
    for i in range(first, end + 1):
        line = lines[i]
        draft = _Draft(label=[], top=line.top, bottom=line.bottom)
        for tok in line.toks:
            w = tok.word
            aligned = False
            if _in_span(w, cols.note_span) and _NOTE_REF.match(w.text):
                draft.note = w.text
                continue
            if w.conf is not None:
                draft.ocr_confs.append(w.conf)
            if tok.number is not None and not tok.is_year and tok.number.value is not None:
                idx, dist = _nearest(cols.edges, w.x1)
                aligned = dist <= COLUMN_TOL * cw * 1.5
            elif tok.is_dash:
                idx, dist = _nearest(cols.edges, w.x1)
                aligned = dist <= DASH_TOL * cw and w.x0 > min(cols.edges) - 12 * cw
            if aligned:
                if cols.note is not None and idx == cols.note:
                    draft.note = w.text
                else:
                    draft.cells[idx] = tok
                draft.x0, draft.x1 = min(draft.x0, w.x0), max(draft.x1, w.x1)
            else:
                draft.label.append(w.text)
                draft.x0, draft.x1 = min(draft.x0, w.x0), max(draft.x1, w.x1)
        label = " ".join(draft.label)
        gap = line.top - lines[i - 1].bottom if i > first else 0.0
        if not draft.cells and draft.note is None:  # label-only line
            if (
                last_draft is not None
                and unlabelled_line == i - 1
                and line.top < lines[i - 1].bottom
            ):
                # the label is printed just below its own amounts and overlaps them
                last_draft.label.append(label)
                last_draft.bottom = max(last_draft.bottom, line.bottom)
                unlabelled_line = -1
                continue
            prev = " ".join(last_draft.label).rstrip().lower() if last_draft else ""
            # a label that stops on a connector word or a hyphen goes on, even in capitals
            lower = label[:1].islower() or (_ends_open(prev) and not label.endswith(":"))
            if (
                last_draft is not None
                and lower
                and not pending
                and gap <= CONTINUATION_PITCHES * pitch
            ):
                last_draft.label.append(label)
                last_draft.bottom = line.bottom
            elif pending and (lower or pending[-1].lower().endswith(_CONNECTORS)):
                pending.append(label)
            else:
                pending = [label]
            continue
        partial_prev = (
            last_draft is not None
            and 0 < len(last_draft.cells) < n_period
            and not label
            and not set(draft.cells) & set(last_draft.cells)
            and gap <= CONTINUATION_PITCHES * pitch
        )
        if partial_prev and last_draft is not None:
            last_draft.cells.update(draft.cells)
            last_draft.bottom = line.bottom
            last_draft.x1 = max(last_draft.x1, draft.x1)
            pending = []
            continue
        joins = pending and (
            not label
            or label[:1].islower()
            # "Net Cash generated from" / "Operating Activities (A) 167.51 ...": the label wrapped
            or _ends_open(pending[-1])
        )
        if joins:
            draft.label = [*pending, *draft.label]
        elif pending:
            active_section = " ".join(pending)
        draft.section_heading = active_section
        pending = []
        drafts.append((draft, []))
        last_draft = draft
        unlabelled_line = i if not label else -1
    del flags
    return drafts, []


def _phrases(words: list[Word], cw: float) -> list[tuple[float, float, float, str]]:
    out: list[tuple[float, float, float, str]] = []
    for line in group_lines(words):
        cur = [line[0]]
        for w in line[1:]:
            if w.x0 - cur[-1].x1 > PHRASE_GAP * cw:
                out.append((cur[0].x0, cur[-1].x1, cur[0].top, " ".join(x.text for x in cur)))
                cur = [w]
            else:
                cur.append(w)
        out.append((cur[0].x0, cur[-1].x1, cur[0].top, " ".join(x.text for x in cur)))
    return out


def _column_headers(
    cols: _Cols, header_words: list[Word], cw: float, single: bool = False
) -> list[str]:
    edges = cols.edges
    spacing = statistics.median([b - a for a, b in zip(edges, edges[1:], strict=False)] or [70.0])
    bounds = [
        (
            (edges[i - 1] + edges[i]) / 2 if i else edges[0] - spacing,
            ((edges[i] + edges[i + 1]) / 2 if i + 1 < len(edges) else edges[i] + spacing / 2),
        )
        for i in range(len(edges))
    ]
    texts: dict[int, list[tuple[float, float, str]]] = {i: [] for i in range(len(edges))}
    for x0, x1, top, text in _phrases(header_words, cw):
        overlaps = [min(x1, hi) - max(x0, lo) for lo, hi in bounds]
        hits = [i for i, o in enumerate(overlaps) if o >= 1.5 * cw]
        if single and len(hits) > 1 and x1 - x0 <= spacing and distinct_dates(text) <= 1:
            # a phrase no wider than one column belongs to one column: the one whose numbers
            # (right-aligned on the edge, about NUMBER_HALF_WIDTH wide) sit nearest its centre
            middle = (x0 + x1) / 2
            hits = [
                min(
                    hits,
                    key=lambda i: abs(middle - (edges[i] - NUMBER_HALF_WIDTH * cw)),
                )
            ]
        for i in hits:
            texts[i].append((top, x0, text))
    return [" ".join(t for _, _, t in sorted(texts[i])) for i in cols.period]


def _word_headers(cols: _Cols, header_words: list[Word], cw: float) -> list[str]:
    """Fallback: each header word goes to one column, the first whose edge is at or right of the
    word's right edge (headers over right-aligned numbers end near the column edge)."""
    edges = [cols.edges[i] for i in cols.period]
    spacing = statistics.median([b - a for a, b in zip(edges, edges[1:], strict=False)] or [70.0])
    tol = COLUMN_TOL * cw
    texts: list[list[Word]] = [[] for _ in edges]
    for word in header_words:
        for pos, edge in enumerate(edges):
            low = edges[pos - 1] + tol if pos else edge - spacing
            if low < word.x1 <= edge + tol:
                texts[pos].append(word)
                break
    return [" ".join(w.text for w in sorted(ws, key=lambda w: (w.top, w.x0))) for ws in texts]


def _periods(headers: list[str]) -> list[tuple[date | None, PeriodKind]]:
    return [parse_period(h) for h in headers]


def _problems(periods: list[tuple[date | None, PeriodKind]], headers: list[str]) -> int:
    """Missing or repeated periods, plus headers that name more than one date (text from a
    neighbouring column ran in, so words like "year" may belong to the neighbour)."""
    ends = [p for p, _ in periods]
    spilled = sum(distinct_dates(h) > 1 or len(_lone_years(h)) > 1 for h in headers)
    return sum(p is None for p in ends) + sum(ends.count(p) - 1 for p in set(ends) if p) + spilled


_BARE_YEAR = re.compile(r"^\s*(?:19|20)\d{2}\s*$")
# a four-digit year that is not one end of a printed range such as "2024-2025"
_LONE_YEAR = re.compile(r"(?<![\d\-\u2013])(?:19|20)\d{2}(?![\d\-\u2013])")


def _lone_years(header: str) -> set[str]:
    """Distinct years a header prints; two mean words from a neighbouring column ran in."""
    return set(_LONE_YEAR.findall(header))


def _stem(header: str) -> str:
    """The header without its one year: the words a group heading shares with its columns."""
    return _LONE_YEAR.sub(" ", header)


def _stem_fits(own: str, neighbour: str) -> bool:
    """A column's own words (year removed) all appear in the neighbour's stem."""
    have = neighbour.lower().split()
    return all(word in have for word in own.lower().split())


def _from_group(
    headers: list[str], periods: list[tuple[date | None, PeriodKind]]
) -> tuple[list[str], list[tuple[date | None, PeriodKind]]]:
    """An undated column printing one year takes the group heading of a dated neighbour.

    "For the six months ended September 30," or "Fiscal" printed once over several bare years
    lands on one column only. A column with a year and no date borrows a neighbour's words
    (year removed) when its own words are among them, the result names a date, and no other
    column already has that date. When both neighbours give a different such date the column
    stays undated: no guess.
    """
    headers, periods = list(headers), list(periods)
    changed = True
    while changed:
        changed = False
        for i, (end, _) in enumerate(periods):
            years = _lone_years(headers[i])
            if end is not None or len(years) != 1:
                continue
            year = next(iter(years))
            taken = {p for p, _ in periods if p}
            options: dict[date, tuple[str, tuple[date | None, PeriodKind]]] = {}
            for j in (i - 1, i + 1):
                if not 0 <= j < len(headers) or periods[j][0] is None:
                    continue
                if len(_lone_years(headers[j])) != 1:
                    continue
                stem = _stem(headers[j])
                if not _stem_fits(_stem(headers[i]), stem):
                    continue
                text = f"{' '.join(stem.split())} {year}"
                found = parse_period(text)
                if found[0] is not None and found[0] not in taken:
                    options[found[0]] = (text, found)
            if len(options) == 1:
                headers[i], periods[i] = next(iter(options.values()))
                changed = True
    return headers, periods


_YEAR_ENDED_LEAD_IN = re.compile(r"\b(?:years?|periods?)\s+ended\s+([A-Za-z]+\s+\d{1,2})\b", re.I)


def _with_lead_in(headers: list[str], header_words: list[Word]) -> list[str]:
    """Columns that print only a year take "year ended <month day>" from the words over the table.

    The lead-in is used only when every period column is a bare year and the header names one
    such phrase; otherwise the headers stay as read.
    """
    if not headers or not all(_BARE_YEAR.match(h) for h in headers):
        return headers
    text = " ".join(x.text for x in sorted(header_words, key=lambda x: (x.top, x.x0)))
    found = {m.group(1) for m in _YEAR_ENDED_LEAD_IN.finditer(text)}
    if len(found) != 1:
        return headers
    lead = f"year ended {found.pop()}"
    return [f"{lead} {h.strip()}" for h in headers]


def _column_periods(
    cols: _Cols, header_words: list[Word], cw: float
) -> tuple[list[str], list[tuple[date | None, PeriodKind]], list[Flag]]:
    """Phrase headers first; word headers when they give fewer missing or repeated periods. A
    period still printed over two columns is dropped from both and flagged, never kept.
    """
    headers = _with_lead_in(_column_headers(cols, header_words, cw), header_words)
    periods = _periods(headers)
    if _problems(periods, headers):
        # fallbacks, kept only when they give fewer missing, repeated or spilled periods: each
        # header word to one column; each narrow phrase to the one column its centre is nearest
        for alt_headers in (
            _word_headers(cols, header_words, cw),
            _with_lead_in(_column_headers(cols, header_words, cw, single=True), header_words),
        ):
            alt = _periods(alt_headers)
            if _problems(alt, alt_headers) < _problems(periods, headers):
                headers, periods = alt_headers, alt
    headers, periods = _from_group(headers, periods)
    ends = [p for p, _ in periods]
    repeated = {p for p in ends if p and ends.count(p) > 1}
    flags = [
        Flag(
            code="PERIOD_DUPLICATE",
            detail=f"{p.isoformat()} read over more than one column",
        )
        for p in sorted(repeated)
    ]
    periods = [(None, PeriodKind.UNKNOWN) if p in repeated else (p, k) for p, k in periods]
    return headers, periods, flags


def _scope(lines: list[_Line], before: int) -> str | None:
    for ln in reversed(lines[max(0, before - CAPTION_LINES) : before]):
        text = ln.text
        for name, pattern in _SCOPES:
            if pattern.search(text):
                return name
        has_c, has_s = re.search(r"consolidated", text, re.I), re.search(r"standalone", text, re.I)
        if has_c and not has_s:
            return "consolidated"
        if has_s and not has_c:
            return "standalone"
    return None


def _confidence(draft: _Draft, cols: _Cols, cw: float) -> Decimal:
    if not draft.cells:
        return Decimal(0)
    tol = COLUMN_TOL * cw * 1.5
    scores = [max(0.0, 1.0 - abs(cols.edges[i] - t.word.x1) / tol) for i, t in draft.cells.items()]
    return Decimal(str(round(statistics.fmean(scores), 3)))


def _to_row(draft: _Draft, cols: _Cols, page_index: int, cw: float) -> Row:
    values: list[Decimal | None] = []
    raw: list[str] = []
    for i in cols.period:
        tok = draft.cells[i]
        values.append(tok.number.value if tok.number else None)
        raw.append(tok.word.text)
    row_flags: list[Flag] = []
    if draft.ocr_confs:
        mean_ocr = sum(draft.ocr_confs, Decimal(0)) / Decimal(len(draft.ocr_confs))
        threshold = load_ocr_line_threshold()
        if mean_ocr < threshold:
            row_flags.append(
                Flag(
                    code="LOW_OCR_CONFIDENCE",
                    detail=(
                        f"mean OCR confidence {mean_ocr.quantize(Decimal('0.001'))} < {threshold}"
                    ),
                )
            )
    return Row(
        label=re.sub(r"^[-\u2013\u2014]\s*", "", " ".join(" ".join(draft.label).split())),
        values=tuple(values),
        raw=tuple(raw),
        pdf_page_index=page_index,
        top=draft.top,
        bottom=draft.bottom,
        box=Box(x0=draft.x0, top=draft.top, x1=draft.x1, bottom=draft.bottom),
        confidence=_confidence(draft, cols, cw),
        note_ref=draft.note,
        section_heading=draft.section_heading,
        flags=tuple(row_flags),
    )


PROSE_WORDS = 8


def _header_start(lines: list[_Line], head_from: int, start: int) -> int:
    """The first header line: the line after the last prose sentence above the table (a paragraph
    that introduces a table often names other dates and must not become column header text).
    """
    for i in range(start - 1, head_from - 1, -1):
        text = lines[i].text.rstrip()
        if len(lines[i].words) >= PROSE_WORDS and text.endswith((".", ":")):
            return i + 1
    return head_from


def read_tables(
    words: Sequence[Word],
    *,
    page_index: int,
    page_width: float,
    page_height: float,
    document_note: str | None = None,
    section: str | None = None,
) -> list[Table]:
    """All tables found on one page. Empty when the page has no aligned numeric columns."""
    if not words:
        return []
    merged = merge_fragments(words)
    lines = [_make_line(ln) for ln in group_lines(merged)]
    cw = statistics.median(w.width / max(len(w.text), 1) for w in merged if len(w.text) >= 3)
    tops = [ln.top for ln in lines]
    pitch = statistics.median([b - a for a, b in zip(tops, tops[1:], strict=False)] or [11.0])
    tables: list[Table] = []
    for start, end in _segments(lines, pitch):
        strong = [i for i in range(start, end + 1) if lines[i].n_cells >= 2]
        head_from = start
        while (
            head_from > 0
            and lines[start].top - lines[head_from - 1].top <= MAX_HEADER_PITCHES * pitch
            and _n_amounts(lines[head_from - 1]) == 0
        ):
            head_from -= 1
        if tables and tables[-1].bottom > lines[head_from].top:
            head_from = start
        header_words = [
            w for i in range(_header_start(lines, head_from, start), start) for w in lines[i].words
        ]
        cols = _columns(lines, strong, cw, header_words)
        if cols is None or not cols.period:
            continue
        initial_section = (
            lines[start - 1].text
            if start > 0 and _n_amounts(lines[start - 1]) == 0 and not lines[start - 1].n_years
            else None
        )
        drafts, _ = _build_drafts(
            lines, start, end, cols, cw, pitch, initial_section=initial_section
        )
        headers, periods, flags = _column_periods(cols, header_words, cw)
        columns = []
        for pos, idx in enumerate(cols.period):
            end_date, kind = periods[pos]
            columns.append(
                Column(
                    index=pos,
                    edge=cols.edges[idx],
                    header=headers[pos],
                    period_end=end_date,
                    kind=kind,
                )
            )
        rows: list[Row] = []
        for draft, _ in drafts:
            n_vals = len(draft.cells)
            if n_vals == 0:
                continue  # a heading with only a note number
            if n_vals != len(cols.period):
                flags.append(
                    Flag(
                        code="ROW_ARITY_MISMATCH",
                        detail=f"{' '.join(draft.label)!r}: {n_vals} values for "
                        f"{len(cols.period)} periods",
                    )
                )
                continue
            rows.append(_to_row(draft, cols, page_index, cw))
        # Caption: the header block plus up to CAPTION_LINES lines above it (a tall header must
        # not push the unit line out of reach).
        caption = [ln.text for ln in reversed(lines[max(0, head_from - CAPTION_LINES) : start])]
        unit = detect_unit(caption, document_note)
        tables.append(
            Table(
                pages=(page_index,),
                columns=tuple(columns),
                rows=tuple(rows),
                unit=unit,
                scope=_scope(lines, start),
                flags=tuple(flags),
                top=lines[start].top,
                bottom=lines[end].bottom,
                section=section,
                caption=tuple(reversed(caption)),
            )
        )
    del page_width, page_height
    return tables
