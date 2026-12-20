"""Statement detector: P&L, balance sheet or cash flow, from structure only (no AI).

Signals, in order: a statement heading in the lines above the table (heading variants), marker
rows (totals that only one statement prints, matched after stripping item enumerators such as
"VI", "(a)" or "1"), then column structure (point-in-time columns plus asset or liability lines
mean a balance sheet). Pages are chosen by a heading plus a unit statement plus numeric lines, or
as the continuation of a statement page by its marker rows. No company name or value is used.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from enum import StrEnum

from app.reading.types import PeriodKind, Table
from app.reading.units import detect_unit


class Statement(StrEnum):
    PNL = "pnl"
    BS = "bs"
    CF = "cf"
    SUMMARY = "summary"  # the "Summary of Restated ... Financial Information" table
    UNKNOWN = "unknown"


MAX_HEADING_CHARS = 120
MIN_NUMERIC_LINES = 8  # a statement page prints at least this many lines of two or more amounts
MIN_CONTINUATION_LINES = 3

_ANNEX = r"(?:annexure\s+[ivxlc\d]+[a-z]?\s*[:\-–—.]?\s*)?"
_QUALIFIERS = (
    r"(?:(?:summary|restated|consolidated|standalone|combined|audited|special\s+purpose|"
    r"interim|condensed|of|the)\s+)*"
)
# What may follow the title on a heading line: "(including ...)", "(continued)", "for the year
# ended ...", "as at ...". Anything else ("Items", "Reconciliation", ":", amounts) is not a heading.
_TAIL = r"\s*(?:\((?:including|continued)[^)]*\)\s*)?(?:(?:for|as\s+at|as\s+on)\b.*)?$"
_HEADINGS: tuple[tuple[Statement, re.Pattern[str]], ...] = tuple(
    (statement, re.compile(rf"^{_ANNEX}{_QUALIFIERS}(?:{body}){_TAIL}"))
    for statement, body in (
        (
            Statement.BS,
            r"statement\s+of\s+assets?\s+(?:and|&)\s+liabilities|balance\s+sheet",
        ),
        (
            Statement.PNL,
            r"statement\s+of\s+profit\s+(?:and|&)\s+loss|profit\s+(?:and|&)\s+loss\s+"
            r"(?:account|statement)",
        ),  # fmt: skip
        (Statement.CF, r"statement\s+of\s+cash\s+flows?|cash\s+flows?\s+statement"),
    )
)
_SUMMARY_HEADING = re.compile(
    r"summary\s+of\s+restated\s+(?:consolidated\s+|standalone\s+)?financial\s+information"
    r"|key\s+(?:financial\s+)?performance\s+indicators|financial\s+(?:kpis?|snapshot|highlights)"
    r"|accounting\s+ratios|basis\s+for\s+(?:the\s+)?issue\s+price"
)
# A per-share block: a "Basic" row and a "Diluted" row (any wording), beside no statement marker.
_EPS_LABEL = re.compile(
    r"^(?:restated\s+)?(?:basic|diluted)(?:\s+(?:eps|earnings?\b.*))?$|^eps\s+(?:basic|diluted)\b"
)
_NET_WORTH_LABELS = frozenset({"net worth", "networth"})
_NOT_A_HEADING = re.compile(r"changes\s+in\s+equity|^notes?\s+to\b", re.I)

_ENUM = r"(?:[ivx]{1,4}|[a-h]|\d{1,2})"
_LEADING_ENUM = re.compile(rf"^(?:{_ENUM}\s+){{1,2}}")
_TRAILING_ENUM = re.compile(rf"(?:\s+{_ENUM})+$")
_MARKERS: tuple[tuple[Statement, re.Pattern[str]], ...] = (
    (Statement.CF, re.compile(
        r"^net cash (?:flows? )?(?:(?:generated|used|from|in|by)\s+)*"
        r"(?:operating|investing|financing) activities")),
    (Statement.CF, re.compile(r"^cash and cash equivalents (?:as )?at the end")),
    (Statement.CF, re.compile(r"^net profit before tax$")),
    (Statement.BS, re.compile(
        r"^total (?:assets|liabilities|equity and liabilities"
        r"|(?:non )?current (?:assets|liabilities))$")),
    (Statement.PNL, re.compile(
        r"^(?:total )?revenue from operations$|^total (?:income|expenses)$")),
)  # fmt: skip
_AMOUNT = re.compile(r"(?<![\w.])\(?\d[\d,]*(?:\.\d+)?\)?(?![\w.])")
_YEAR = re.compile(r"^(?:19|20)\d{2}$")


def normalise_label(label: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", label.lower()).split())


def strip_enumerators(normalised: str) -> str:
    """'vi net cash from operating activities a' -> 'net cash from operating activities'."""
    return _TRAILING_ENUM.sub("", _LEADING_ENUM.sub("", normalised)).strip()


def classify_heading(line: str) -> Statement:
    text = " ".join(line.lower().split())
    if not text or len(text) > MAX_HEADING_CHARS or _NOT_A_HEADING.search(text):
        return Statement.UNKNOWN
    for statement, pattern in _HEADINGS:
        if pattern.search(text):
            return statement
    return Statement.UNKNOWN


def marker_statement(labels: Sequence[str]) -> Statement:
    found = {strip_enumerators(normalise_label(label)) for label in labels}
    for statement in (Statement.CF, Statement.BS, Statement.PNL):
        if any(p.search(text) for s, p in _MARKERS if s is statement for text in found):
            return statement
    return Statement.UNKNOWN


def _heading_of(lines: Sequence[str]) -> Statement:
    """The heading nearest the table: scan the caption from the bottom up."""
    for line in reversed(lines):
        statement = classify_heading(line)
        if statement is not Statement.UNKNOWN:
            return statement
    return Statement.UNKNOWN


def _is_per_share_block(labels: Sequence[str]) -> bool:
    kinds = {
        "basic" if "basic" in t else "diluted"
        for t in labels
        if _EPS_LABEL.match(strip_enumerators(t))
    }
    return kinds == {"basic", "diluted"}


def detect_statement(table: Table) -> Statement:
    if any(_SUMMARY_HEADING.search(" ".join(line.lower().split())) for line in table.caption):
        return Statement.SUMMARY
    heading = _heading_of(table.caption)
    if heading is not Statement.UNKNOWN:
        return heading
    marked = marker_statement([r.label for r in table.rows])
    if marked is not Statement.UNKNOWN:
        return marked
    labels = [normalise_label(r.label) for r in table.rows]
    if any(strip_enumerators(t) in _NET_WORTH_LABELS for t in labels):
        return Statement.SUMMARY  # a ratio / key-figure table: net worth beside other indicators
    if _is_per_share_block(labels):
        return Statement.SUMMARY  # basic and diluted rows, and nothing else that marks a statement
    point_in_time = bool(table.columns) and all(c.kind is PeriodKind.POINT for c in table.columns)
    if point_in_time and any(("assets" in t or "liabilities" in t) for t in labels):
        return Statement.BS
    return Statement.UNKNOWN


def _numeric_lines(lines: Sequence[str]) -> int:
    return sum(
        1
        for line in lines
        if sum(1 for m in _AMOUNT.findall(line) if not _YEAR.match(m.strip("()"))) >= 2
    )


def _has_unit(lines: Sequence[str]) -> bool:
    return any(detect_unit([line]).scale is not None for line in lines)


def page_statement(text: str) -> Statement:
    """A statement page prints a heading (any position), a unit statement and amount lines."""
    lines = [line for line in text.splitlines() if line.strip()]
    heading = _heading_of(lines)
    if heading is Statement.UNKNOWN or not _has_unit(lines):
        return Statement.UNKNOWN
    return heading if _numeric_lines(lines) >= MIN_NUMERIC_LINES else Statement.UNKNOWN


def statement_pages(texts: Sequence[str]) -> dict[int, Statement]:
    """Statement pages, plus a page right after one that carries no heading of its own, prints
    amount lines and has a marker row of the same statement (a continuation)."""
    found: dict[int, Statement] = {}
    for index, text in enumerate(texts):
        kind = page_statement(text)
        if kind is not Statement.UNKNOWN:
            found[index] = kind
            continue
        previous = found.get(index - 1)
        lines = [line for line in text.splitlines() if line.strip()]
        if previous is None or _heading_of(lines) is not Statement.UNKNOWN:
            continue
        labels = [_AMOUNT.sub(" ", line) for line in lines]
        if _numeric_lines(lines) >= MIN_CONTINUATION_LINES and marker_statement(labels) is previous:
            found[index] = previous
    return found
