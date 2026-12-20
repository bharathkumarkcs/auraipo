"""Two guarded gap fillers that run after the table reader (rules only, no AI).

1. Text-line statement reading. When the table reader found no value for a headline term (revenue,
   total income, PAT, diluted EPS, CFO, net worth, total equity) in a period, and a page titled as a
   financial statement prints that term on one text line under a dated header, the text-line reading
   (the same rule the blind second reader uses) fills the gap. It is flagged `TEXT_LINE_ONLY` (one
   reader only, a doubt flag for the reviewer). Consolidated pages are preferred to standalone ones.
2. Net worth from total equity. Where a date has total equity but no "Net Worth" row anywhere, the
   total equity (consolidated first) is offered as net worth, flagged `NET_WORTH_FROM_EQUITY` so the
   reviewer sees the basis. Where a printed "Net Worth" row (often a KPI with its own definition)
   differs from total equity, both are kept: the equity candidate is added beside it, also flagged
   `NET_WORTH_DEFINITIONS_DIFFER`, and the reviewer chooses. Nothing is resolved silently.
No value is changed or removed; only empty slots are filled.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from app.extract.bank_fields import load_key_aliases
from app.reading.pipeline import FOUND, STATEMENT_TITLE, ExtractedCandidate
from app.reading.second_reader import read_page_terms

TEXT_LINE_ONLY = "TEXT_LINE_ONLY"
NET_WORTH_FROM_EQUITY = "NET_WORTH_FROM_EQUITY"
NET_WORTH_DEFINITIONS_DIFFER = "NET_WORTH_DEFINITIONS_DIFFER"
TITLE_LINES = 15
_CONSOLIDATED = re.compile(r"\bconsolidated\b", re.I)
_STANDALONE = re.compile(r"\bstandalone\b", re.I)
_RANK = {"consolidated": 0, None: 1, "standalone": 2}
_AMPERSAND_PNL = re.compile(r"profit\s*&\s*loss", re.I)


def _slot(c: ExtractedCandidate, aliases: dict[str, str]) -> tuple[str, str]:
    base, _, rest = c.field_key.partition("[")
    if c.period_end is not None:
        period = c.period_end.isoformat()
    else:
        period = rest.rstrip("]") if rest else "STATIC"
    return aliases.get(base, base), period


def _page_scope(text: str) -> str | None:
    head = "\n".join(text.split("\n")[:TITLE_LINES])
    if _CONSOLIDATED.search(head):
        return "consolidated"
    if _STANDALONE.search(head):
        return "standalone"
    return None


def _is_statement(text: str) -> bool:
    head = "\n".join(text.split("\n")[:TITLE_LINES])
    return bool(STATEMENT_TITLE.search(head) or _AMPERSAND_PNL.search(head))


def _candidate(
    key: str,
    period: date,
    value: Decimal,
    page: int,
    scope: str | None,
    flag: str,
    excerpt: str,
) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key=key,
        kind="financial",
        status=FOUND,
        value_decimal=value,
        value_text=None,
        period_key=f"text:{period.isoformat()}",
        period_end=period,
        scope=scope,
        unit_scale=None,
        page_index0=page,
        box=None,
        excerpt=excerpt[:128],
        confidence=Decimal("0"),
        flags=(flag,),
    )


def fill_from_text_lines(
    candidates: Sequence[ExtractedCandidate], texts: Sequence[str]
) -> list[ExtractedCandidate]:
    """New candidates for headline slots the table reader left empty (see module docstring)."""
    aliases = load_key_aliases()
    have = {_slot(c, aliases) for c in candidates if c.status == FOUND}
    best: dict[tuple[str, date], tuple[int, int, Decimal, str | None]] = {}
    for page, text in enumerate(texts):
        if not _is_statement(text):
            continue
        scope = _page_scope(text)
        for (key, period), value in read_page_terms(text).items():
            if (aliases.get(key, key), period.isoformat()) in have:
                continue
            rank = (_RANK[scope], page)
            current = best.get((key, period))
            if current is None or rank < current[:2]:
                best[(key, period)] = (*rank, value, scope)
    return [
        _candidate(
            key, period, value, page, scope, TEXT_LINE_ONLY,
            f"text line on page {page + 1} (one reader only)",
        )
        for (key, period), (_, page, value, scope) in sorted(best.items(), key=lambda kv: kv[0][0])
    ]  # fmt: skip


def net_worth_fallback(
    candidates: Sequence[ExtractedCandidate],
) -> list[ExtractedCandidate]:
    """Total equity offered as net worth (see module docstring): alone where a date has no Net Worth
    row, and beside a printed Net Worth row whose value differs (two definitions, reviewer picks).
    """
    aliases = load_key_aliases()
    printed: dict[str, set[Decimal]] = {}
    for c in candidates:
        if c.status == FOUND and _slot(c, aliases)[0] == "fin.net_worth":
            printed.setdefault(_slot(c, aliases)[1], set()).add(c.value_decimal or Decimal(0))
    equity: dict[date, ExtractedCandidate] = {}
    for c in candidates:
        if c.status != FOUND or c.field_key.split("[", 1)[0] != "bs.total_equity":
            continue
        if c.period_end is None or c.value_decimal is None:
            continue
        if c.value_decimal in printed.get(c.period_end.isoformat(), set()):
            continue  # the same figure is already printed as net worth
        current = equity.get(c.period_end)
        rank = (_RANK.get(c.scope, 1), c.page_index0)
        if current is None or rank < (_RANK.get(current.scope, 1), current.page_index0):
            equity[c.period_end] = c
    out = []
    for period, c in sorted(equity.items()):
        differs = period.isoformat() in printed
        reason = (
            "total equity, shown beside a printed Net Worth of a different definition"
            if differs
            else "total equity (no Net Worth row for this date)"
        )
        added = _candidate(
            "fin.net_worth", period, c.value_decimal, c.page_index0, c.scope,  # type: ignore[arg-type]
            NET_WORTH_FROM_EQUITY, f"{reason}: {c.excerpt}",
        )  # fmt: skip
        if differs:
            added = added.model_copy(update={"flags": (*added.flags, NET_WORTH_DEFINITIONS_DIFFER)})
        out.append(added)
    return out
