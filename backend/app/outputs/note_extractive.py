"""Extractive AI-draft sections for the IC note: the document's own sentences, verbatim, with pages.

The note template has sections beyond the 25 bank fields (business overview, strategies, strengths,
promoter background, credit rating, shareholding, valuation and peers, anchor, financial analysis,
directors). For each one a layout rule finds the chapter heading (never on a contents page) and
quotes up to a few whole sentences that sit on one page. Every quote is checked with the verbatim
quote verifier (`quote_on_page`) before it is used. Nothing is generated, summarised or computed:
the text is labelled "AI-draft" for the reviewer and a section with no match says "Not available".
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from app.outputs.note import Claim, Unavailable
from app.trust.citation import quote_on_page

MAX_SENTENCE = 420
MIN_SENTENCE = 40
MAX_HEADING_LINE = 70
TOC_LINES = 6
DEFAULT_WINDOW = 3
BADGE = "AI DRAFT"
LABEL = "AI-draft, quoted from PDF page"
NOT_FOUND = "Not available: no matching section was found in the offer document"

_TOC_LINE = re.compile(r"(?:\.{3,}|\s)\s*\d{1,4}\s*$")
_SENTENCE_END = re.compile(r"(?<=[a-z0-9)%][.])\s+(?=[A-Z(])")
_BLANK = "[●]"


class PeriodRow(Protocol):
    @property
    def field_key(self) -> str: ...
    @property
    def period_key(self) -> str: ...


@dataclass(frozen=True)
class SectionRule:
    key: str
    heading: re.Pattern[str] | None  # None: search sentences across the whole document
    keep: re.Pattern[str] | None = None  # a sentence must match this
    start: re.Pattern[str] | None = None  # optional sub-heading to start from
    sentences: int = 3
    window: int = DEFAULT_WINDOW


def _h(pattern: str, flags: int = 0) -> re.Pattern[str]:
    return re.compile(rf"^\s*(?:{pattern})\s*$", flags)


RULES: tuple[SectionRule, ...] = (
    SectionRule(
        "business_overview",
        _h(r"OUR BUSINESS|BUSINESS OVERVIEW|Our Business"),
        start=_h(r"Overview|OVERVIEW|Business Overview|Company Overview|BUSINESS OVERVIEW"),
    ),
    SectionRule(
        "business_strategies",
        _h(
            r"OUR (?:KEY |BUSINESS |GROWTH )?STRATEG(?:Y|IES)|Our (?:Key |Business |Growth )?"
            r"Strateg(?:y|ies)|(?:KEY )?BUSINESS STRATEG(?:Y|IES)|(?:Key )?Business"
            r" Strateg(?:y|ies)"
        ),
    ),
    SectionRule(
        "strengths",
        _h(
            r"OUR (?:KEY |COMPETITIVE )?STRENGTHS|Our (?:Key |Competitive )?Strengths"
            r"|(?:KEY |COMPETITIVE )STRENGTHS|(?:Key |Competitive )Strengths"
        ),
    ),
    SectionRule(
        "promoter_background",
        _h(r"OUR PROMOTERS? AND (?:THE )?PROMOTER GROUP|Our Promoters? and Promoter Group"),
        keep=re.compile(r"Promoter"),
    ),
    SectionRule(
        "rating_agency",
        None,
        keep=re.compile(r"credit\s+rating", re.IGNORECASE),
        sentences=2,
    ),
    SectionRule(
        "anchor_assessment",
        None,
        keep=re.compile(
            r"Anchor\s+Investor[^.]*(?:60%|one-third|allocat)|(?:60%|allocat)[^.]*Anchor\s+Investor"
        ),
        sentences=2,
    ),
    SectionRule(
        "peer_comparison",
        _h(
            r"(?:Comparison|COMPARISON) (?:of|OF) (?:Accounting|accounting|ACCOUNTING) "
            r"(?:Ratios|ratios|RATIOS) (?:with|WITH) .*(?:peers|Peers|PEERS).*"
            r"|(?:Comparison|COMPARISON) (?:with|WITH) .*(?:peers|Peers|PEERS).*"
            r"|(?:Peer|PEER) (?:Comparison|COMPARISON|Group Comparison)"
        ),
        sentences=2,
        window=1,
    ),
    SectionRule(
        "shareholding",
        None,
        keep=re.compile(
            r"Promoters?\b[^.]*\d+(?:\.\d+)?\s?%[^.]*(?:pre-(?:Offer|Issue)|paid[- ]up)",
            re.IGNORECASE,
        ),
        sentences=2,
    ),
    SectionRule(
        "financial_analysis",
        _h(r"MANAGEMENT['’]S DISCUSSION AND ANALYSIS.*"),
        keep=re.compile(r"revenue from operations", re.IGNORECASE),
        window=25,
    ),
    SectionRule(
        "other_directors",
        _h(r"OUR MANAGEMENT|Our Management"),
        keep=re.compile(r"\bBoard\b[^.]*\bDirectors?\b|\bDirectors?\b[^.]*\bBoard\b"),
        sentences=2,
    ),
)
EXTRACTIVE_KEYS: tuple[str, ...] = tuple(r.key for r in RULES)


def is_contents_page(text: str) -> bool:
    """A contents or index page: many lines that end in a page number."""
    lines = [ln for ln in text.split("\n") if ln.strip()]
    return sum(bool(_TOC_LINE.search(ln)) and ln[:1].isalpha() for ln in lines) >= TOC_LINES


def _is_heading(line: str, following: str) -> bool:
    text = line.strip()
    return (
        bool(text)
        and len(text) <= MAX_HEADING_LINE
        and not text.endswith((".", ",", ";", ":"))
        and following.strip()[:1].isupper()
    )


def _paragraphs(lines: Sequence[str]) -> Iterable[str]:
    """Join wrapped body lines; a heading-like line or a blank line ends a paragraph."""
    buffer: list[str] = []
    for at, line in enumerate(lines):
        following = lines[at + 1] if at + 1 < len(lines) else ""
        if not line.strip() or line.strip().isdigit() or _is_heading(line, following):
            if buffer:
                yield " ".join(buffer)
            buffer = []
            continue
        buffer.append(line.strip())
    if buffer:
        yield " ".join(buffer)


def _good(sentence: str) -> bool:
    return (
        MIN_SENTENCE <= len(sentence) <= MAX_SENTENCE
        and sentence[:1].isupper()
        and sentence.endswith(".")
        and _BLANK not in sentence
        and "...." not in sentence
        and sum(ch.isalpha() for ch in sentence) * 2 > len(sentence)
    )


def page_sentences(lines: Sequence[str]) -> list[str]:
    out: list[str] = []
    for paragraph in _paragraphs(lines):
        out += [s.strip() for s in _SENTENCE_END.split(paragraph) if _good(s.strip())]
    return out


def _find_heading(pages: Sequence[str], pattern: re.Pattern[str]) -> tuple[int, int] | None:
    for index, text in enumerate(pages):
        if is_contents_page(text):
            continue
        for at, line in enumerate(text.split("\n")):
            if pattern.match(line):
                return index, at
    return None


def _from_heading(pages: Sequence[str], rule: SectionRule) -> list[tuple[int, str]]:
    assert rule.heading is not None
    hit = _find_heading(pages, rule.heading)
    if hit is None:
        return []
    first, at = hit
    spans = [(first, pages[first].split("\n")[at + 1 :])]
    spans += [
        (p, pages[p].split("\n"))
        for p in range(first + 1, min(len(pages), first + 1 + rule.window))
    ]
    if rule.start is not None:
        for number, (page, lines) in enumerate(spans):
            starts = [i for i, ln in enumerate(lines) if rule.start.match(ln)]
            if starts:
                spans = [(page, lines[starts[0] + 1 :]), *spans[number + 1 :]]
                break
    out: list[tuple[int, str]] = []
    for page, lines in spans:
        out += [(page, s) for s in page_sentences(lines)]
    return out


def _anywhere(pages: Sequence[str]) -> Iterable[tuple[int, str]]:
    for index, text in enumerate(pages):
        if not is_contents_page(text):
            for sentence in page_sentences(text.split("\n")):
                yield index, sentence


def _sentences_for(pages: Sequence[str], rule: SectionRule) -> list[tuple[int, str]]:
    pool: Iterable[tuple[int, str]] = (
        _from_heading(pages, rule) if rule.heading is not None else _anywhere(pages)
    )
    chosen: list[tuple[int, str]] = []
    seen: set[str] = set()
    for page, sentence in pool:
        if rule.keep is not None and not rule.keep.search(sentence):
            continue
        if sentence in seen or not quote_on_page(sentence, pages[page]):
            continue
        seen.add(sentence)
        chosen.append((page, sentence))
        if len(chosen) >= rule.sentences:
            break
    return chosen


def _printed(page_text: str) -> str:
    first = page_text.strip().split("\n", 1)[0].strip()
    return first if first.isdigit() else "not printed"


def extractive_claims(
    pages: Sequence[str], *, file_name: str, skip: Iterable[str] = ()
) -> dict[str, Claim]:
    """Claims for the extractive sections not in `skip`; a section with no verified quote is
    absent.
    """
    skipped = set(skip)
    out: dict[str, Claim] = {}
    for rule in RULES:
        if rule.key in skipped:
            continue
        parts = [
            Claim(
                rule.key,
                f'{LABEL} {page + 1}: "{sentence}"',
                BADGE,
                file_name,
                page,
                _printed(pages[page]),
                f"extractive:{rule.key}@p{page}:{n}",
            )
            for n, (page, sentence) in enumerate(_sentences_for(pages, rule))
        ]
        if parts:
            lead = parts[0]
            out[rule.key] = Claim(
                lead.key, lead.text, lead.badge, lead.file_name, lead.pdf_page_index,
                lead.printed_page, lead.evidence_id, extra=tuple(parts[1:]),
            )  # fmt: skip
    return out


def extractive_unavailable(claims: Mapping[str, Claim]) -> dict[str, Unavailable]:
    return {
        key: Unavailable(key, "NOT_IN_PUBLIC_DOCUMENTS", NOT_FOUND)
        for key in EXTRACTIVE_KEYS
        if key not in claims
    }


DEFAULT_YEAR_ENDS = ("2026-03-31", "2025-03-31", "2024-03-31")
_FULL_YEAR = re.compile(r"^FULL_YEAR:(\d{4}-\d{2}-\d{2})$")


def aligned_year_ends(rows: Iterable[PeriodRow]) -> tuple[str, str, str]:
    """The document's latest three full-year ends (newest first), from its financial candidates.

    Older filings print other years than the note's default FY26/FY25/FY24; the note follows the
    document's own latest year instead of showing nothing.
    """
    facts = {
        (r.field_key, m.group(1))
        for r in rows
        if r.field_key.startswith("fin.") and (m := _FULL_YEAR.match(r.period_key))
    }
    if not facts:
        return DEFAULT_YEAR_ENDS
    # the usual year-end month is the month-day most facts share; a lone stub date never moves it
    month_days = Counter(end[4:] for _key, end in facts)
    usual = max(month_days, key=lambda md: (month_days[md], md))
    latest = max(end for _key, end in facts if end[4:] == usual)
    year, rest = int(latest[:4]), latest[4:]
    return (latest, f"{year - 1}{rest}", f"{year - 2}{rest}")
