"""Check that every quoted clause in the source register occurs word for word in its official text.

Result per source: LOCATED (exactly one place), AMBIGUOUS (more than one place: a reviewer must
pick), NOT_FOUND (the text was supplied and the words are not in it) or TEXT_NOT_LOADED (no text
was supplied for that document, so nothing can be said). A quote may hold " ... " where the
original elides words: each part must occur, in order. Case, spacing and quote marks are ignored;
no word is ever changed or guessed.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

LOCATED = "LOCATED"
AMBIGUOUS = "AMBIGUOUS"
NOT_FOUND = "NOT_FOUND"
TEXT_NOT_LOADED = "TEXT_NOT_LOADED"
REPORT_PATH = Path(__file__).resolve().parents[3] / "reports" / "policy_quote_check.md"
_ELLIPSIS = re.compile(r"\s*(?:\.{3}|…)\s*")
_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "\u00a0": " "})


@dataclass(frozen=True)
class ClauseCheck:
    source_id: str
    status: str
    matches: int


def normalise(text: str) -> str:
    return " ".join(text.translate(_QUOTES).lower().split())


def _count_in_order(parts: list[str], text: str) -> int:
    """How many places the first part starts a run in which all parts follow in order."""
    count = 0
    start = text.find(parts[0])
    while start != -1:
        cursor = start + len(parts[0])
        ok = True
        for part in parts[1:]:
            found = text.find(part, cursor)
            if found == -1:
                ok = False
                break
            cursor = found + len(part)
        count += ok
        start = text.find(parts[0], start + 1)
    return count


def locate_quote(quote: str, document_text: str) -> tuple[str, int]:
    parts = [normalise(p) for p in _ELLIPSIS.split(quote) if p.strip()]
    if not parts:
        return NOT_FOUND, 0
    matches = _count_in_order(parts, normalise(document_text))
    if matches == 0:
        return NOT_FOUND, 0
    return (LOCATED if matches == 1 else AMBIGUOUS), matches


def check_sources(
    sources: Mapping[str, Mapping[str, object]], texts: Mapping[str, str]
) -> list[ClauseCheck]:
    """`sources`: the register's `sources` map (document, quote). `texts`: document id to text."""
    results: list[ClauseCheck] = []
    for source_id, entry in sources.items():
        text = texts.get(str(entry["document"]))
        if text is None:
            results.append(ClauseCheck(source_id, TEXT_NOT_LOADED, 0))
            continue
        status, matches = locate_quote(str(entry["quote"]), text)
        results.append(ClauseCheck(source_id, status, matches))
    return results


def quote_review_fields(checks: Sequence[ClauseCheck]) -> dict[str, dict[str, str | bool]]:
    """Fields for policy route/screen data, keyed by clause source id."""
    return {
        item.source_id: {
            "quote_status": item.status,
            "quote_needs_person": item.status in {AMBIGUOUS, NOT_FOUND, TEXT_NOT_LOADED},
            "quote_review_message": (
                "quote needs a person to check"
                if item.status in {AMBIGUOUS, NOT_FOUND, TEXT_NOT_LOADED}
                else ""
            ),
        }
        for item in checks
    }


def load_report_statuses(path: Path = REPORT_PATH) -> dict[str, str]:
    """Read the latest saved result from the tool that runs `check_sources`."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {}
    statuses: dict[str, str] = {}
    known = {LOCATED, AMBIGUOUS, NOT_FOUND, TEXT_NOT_LOADED}
    for line in lines:
        columns = [column.strip() for column in line.strip().strip("|").split("|")]
        if len(columns) == 3 and columns[0].startswith("PUB.") and columns[2] in known:
            statuses[columns[0]] = columns[2]
    return statuses


def reported_quote_fields(
    source_ids: Sequence[str], path: Path = REPORT_PATH
) -> dict[str, dict[str, str | bool]]:
    """Unreported sources stay TEXT_NOT_LOADED and require a person to check."""
    statuses = load_report_statuses(path)
    return quote_review_fields(
        [
            ClauseCheck(source_id, statuses.get(source_id, TEXT_NOT_LOADED), 0)
            for source_id in source_ids
        ]
    )
