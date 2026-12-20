"""Deterministic text-fact rules for issuer and offer fields (P3.2 extension). No AI.

Each rule is a regular expression over one page's text, a normaliser and a field key. The first
page that matches wins; the page index (0-based) and the matched text are kept as evidence. A
rule that does not match gives nothing: no default is ever filled in. Values are strings:
digits without grouping, money with its printed decimals, dates as ISO.
"""

# ruff: noqa: E501

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime
from decimal import Decimal

from app.extract.chapter_rank import chapter_penalty
from app.extract.facts_common import (
    BLANK,
    FOUND,
    NOT_DISCLOSED,
    Fact,
    PageCandidate,
    one_line,
    pick_primary_fact,
    restore_printed_case,
)
from app.extract.facts_cover import extract_cover_facts
from app.extract.facts_names import extend_wrapped_name
from app.extract.facts_objects import extract_objects_facts
from app.extract.facts_offer import extract_offer_facts
from app.extract.facts_peers import peer_pe_facts
from app.extract.facts_structural import extract_structural_facts
from app.extract.facts_tables import extract_table_facts
from app.extract.facts_text import TEXT_RULES
from app.reading.sections import SectionIndex
from app.reading.types import Word

_PEER_PAGE = re.compile(r"\bpeers?\b", re.I)
_PE_WORD = re.compile(r"P\s*/\s*E\b")


def _digits(text: str) -> str:
    return text.replace(",", "")


def _money(text: str) -> str:
    return str(Decimal(text.replace(",", "")))


def _iso_date(text: str) -> str:
    return (
        datetime.strptime(" ".join(text.replace(",", " ").split()), "%B %d %Y").date().isoformat()
    )


def _same(text: str) -> str:
    return text.strip()


def _or_blank(inner: Callable[[str], str]) -> Callable[[str], str | None]:
    """Wrap a normaliser: the printed blank [●] becomes None (not disclosed), never a guess."""

    def wrapped(text: str) -> str | None:
        return None if text.strip() == BLANK else inner(text)

    return wrapped


def _clock_24h(text: str) -> str:
    match = re.fullmatch(r"(\d{1,2}):(\d{2})\s*([ap])m", text.strip(), re.IGNORECASE)
    if match is None:
        raise ValueError(f"unreadable time: {text!r}")
    hour, minute = int(match.group(1)) % 12, match.group(2)
    hour += 12 if match.group(3).lower() == "p" else 0
    return f"{hour:02d}:{minute} on Bid/Offer Closing Date"


_DATE = r"([A-Za-z]+\s+\d{1,2},?\s+\d{4})"
_I = re.IGNORECASE
RULES: list[tuple[str, int, re.Pattern[str], Callable[[str], str | None]]] = [
    ("issue.document_date", 1, re.compile(r"RED HERRING PROSPECTUS\s*\n\s*Dated\s+" + _DATE), _iso_date),
    ("issuer.cin", 1, re.compile(r"CORPORATE IDENTITY NUMBER:\s*([A-Z]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6})", _I), _same),
    ("issuer.registration_number", 1, re.compile(r"Registration Number:\s*(\d+)"), _same),
    ("issuer.statutory_auditor_frn", 1, re.compile(r"\bFRN\s+(\d{6}[A-Z])"), _same),
    ("issue.ofs_shares", 1, re.compile(r"Offer for Sale\s*(?:\(\d\))?\s*Up to ([\d,]+) Equity Shares"), _digits),
    ("issue.ofs_shares", 1, re.compile(r"\bOffer\s+for\s+Sale\s+of\s+up\s+to\s+([\d,]+)\s+Equity\s+Shares", re.I), _digits),
    ("issue.employee_reservation_shares", 1, re.compile(r"Employee Reservation Portion\s*(?:\(\d\))?\s*Up to ([\d,]+)"), _digits),
    ("issue.face_value", 1, re.compile(r"Equity Shares of face value of ₹\s*(\d+(?:\.\d+)?) each"), _same),
    ("issue.board_authorisation_date", 1, re.compile(r"resolution passed at their meeting dated " + _DATE), _iso_date),
    ("issue.anchor_bidding_date", 1, re.compile(r"Anchor\s+Investor\s+Bidding\s+Date\s+\w+day,\s+" + _DATE, _I), _iso_date),
    ("issue.bid_open_date", 1, re.compile(r"Bid/Offer\s+opens\s+on\s+\w+day,\s+" + _DATE, _I), _iso_date),
    ("issue.bid_close_date", 1, re.compile(r"Bid/Offer\s+closes\s+on\s*(?:\(\d\))?\s*\w+day,\s+" + _DATE, _I), _iso_date),
    ("capital.authorised_equity_shares", 1, re.compile(r"AUTHORISED SHARE CAPITAL\s*(?:\(\d\))?\s*1\.\s*([\d,]+) Equity Shares"), _digits),
    ("capital.paid_up_equity_value", 1, re.compile(r"\nTotal\s+([\d,]+\.\d{2})\s*\nC\) PRESENT OFFER"), _money),
    ("capital.securities_premium_before_offer", 1, re.compile(r"Before the Offer\s+([\d,]+\.\d{2})"), _money),
]  # fmt: skip

# A price band quoted in the bidding illustration ("assume a Price Band of ...") is not the offer's.
_NOT_EXAMPLE = r"(?<!assume a )(?<!assuming a )(?<!assumed a )"
_AMT = r"(\[●\]|[\d,]+(?:\.\d+)?)"
RULES += [
    ("issue.price_floor", 1, re.compile(_NOT_EXAMPLE + r"Price Band of ₹\s*" + _AMT + r"\s*to\s*₹\s*" + _AMT), _or_blank(_money)),
    ("issue.price_cap", 2, re.compile(_NOT_EXAMPLE + r"Price Band of ₹\s*" + _AMT + r"\s*to\s*₹\s*" + _AMT), _or_blank(_money)),
    ("issue.ofs_value", 1, re.compile(r"Offer for Sale\s*(?:\(\d\))?\s*Up to [\d,]+ Equity Shares of face value of ₹\s*\d+ each,\s*aggregating\s*to ₹\s*" + _AMT + r"\s*million"), _or_blank(_money)),
    ("issue.offer_expenses", 1, re.compile(r"Offer expenses are estimated to be approximately ₹\s*" + _AMT + r"\s*million"), _or_blank(_money)),
    ("issue.pre_offer_shares", 1, re.compile(r"outstanding\s+prior\s+to\s+(?:and\s+after\s+)?the\s+(?:Offer|Issue)\b.{0,160}?(\[●\]|\d[\d,]{4,})\s+Equity\s+Shares", _I | re.S), _or_blank(_digits)),
    ("issue.post_offer_shares", 1, re.compile(r"outstanding\s+(?:prior\s+to\s+and\s+)?after\s+the\s+(?:Offer|Issue)\b.{0,160}?(\[●\]|\d[\d,]{4,})\s+Equity\s+Shares", _I | re.S), _or_blank(_digits)),
    ("issue.icdr_eligibility_regulation", 1, re.compile(r"in accordance with Regulation (6\([12]\)) of the SEBI ICDR Regulations", _I), lambda t: f"Regulation {t}"),
    ("issue.anchor_max_share_of_qib", 1, re.compile(r"may allocate up to (\d+)% of the QIB Portion to Anchor Investors"), _same),
    ("issue.mutual_fund_share_net_qib", 1, re.compile(r"Mutual Funds only \((\d+)% of\s+the Net QIB Portion\)"), _same),
    ("issue.nii_min_share_net_offer", 1, re.compile(r"Not less than (\d+)% of the Net Offer shall be available for allocation to Non-Institutional"), _same),
    ("issue.employee_max_bid", 1, re.compile(r"maximum Bid Amount does not exceed ₹\s*(\d+(?:\.\d+)?)\s*million"), _same),
    ("issue.upi_mandate_end", 1, re.compile(r"UPI mandate end time and date shall be at (\d{1,2}:\d{2}\s*[ap]m) on the Bid/Offer Closing Date", _I), _clock_24h),
    ("lockin.anchor_50pct_period", 1, re.compile(r"50% of the Equity Shares Allotted to Anchor Investors under the Anchor Investor Portion shall be locked-in for\s+a period (?:of )?(\d+) days"), lambda t: f"{t} days"),
    ("lockin.anchor_other_50pct_period", 1, re.compile(r"remaining 50% of the Equity Shares Allotted to Anchor\s+Investors in the Anchor Investor Portion shall be locked-in for a period of (\d+) days"), lambda t: f"{t} days"),
    ("objects.purpose", 1, re.compile(r"(The objects of the (?:Offer|Issue) (?:are|is)\b[^.]*\.|Our Company proposes to utili[sz]e the Net Proceeds[^.]*\.)", re.S), one_line),
    ("objects.proceeds_to_company", 0, re.compile(r"Our Company will not receive any proceeds from the Offer"), _same),
    ("valuation.pe_at_cap_price", 2, re.compile(r"Based on basic EPS for Fiscal 2026\s+" + _AMT + r"\s+" + _AMT), _or_blank(_same)),
]  # fmt: skip


_COVER_PAGES = 3
_DEF_PAGE = re.compile(r"(?:^|\n)Term\s+Description\b|DEFINITIONS AND ABBREVIATIONS", re.I)
_RISK_PAGE = re.compile(
    r"^\s*(?:INTERNAL\s+)?RISK FACTORS\s*$|^\s*\d+\.\s+(?:Our Company|We |Any )\b",
    re.M,
)
_OFFER_SECTION = re.compile(r"^\s*(?:THE OFFER|OFFER STRUCTURE)\s*$", re.M)
_OBJECTS_SECTION = re.compile(
    r"^\s*OBJECTS OF THE OFFER\s*$|^\s*Utilisation of (?:the )?(?:Offer|Net) Proceeds",
    re.M,
)
_COVER_ORIGIN_KEYS = {
    "issue.document_date",
    "issue.type",
    "issue.designated_stock_exchange",
    "issue.anchor_bidding_date",
    "issue.bid_open_date",
    "issue.bid_close_date",
    "issue.upi_mandate_end",
}


def _page_rank(key: str, page_index: int, text: str, sections: SectionIndex | None = None) -> int:
    """D10 section ranking: relevant section statement/table first, cover and definitions secondary."""
    return _base_rank(key, page_index, text) + chapter_penalty(key, page_index, sections)


def _base_rank(key: str, page_index: int, text: str) -> int:
    if key.startswith("objects."):
        if _OBJECTS_SECTION.search(text):
            return 0
        if (
            page_index >= _COVER_PAGES
            and not _RISK_PAGE.search(text)
            and not _DEF_PAGE.search(text)
        ):
            return 1
        return 2 if page_index < _COVER_PAGES else 3
    if key.startswith("issue.") and key not in _COVER_ORIGIN_KEYS:
        if _OFFER_SECTION.search(text):
            return 0
        if (
            page_index >= _COVER_PAGES
            and not _RISK_PAGE.search(text)
            and not _DEF_PAGE.search(text)
        ):
            return 1
        return 2 if page_index < _COVER_PAGES else 3
    return 0


def extract_facts(
    pages: Sequence[str],
    page_words: Callable[[int], Sequence[Word]] | None = None,
    sections: SectionIndex | None = None,
) -> list[Fact]:
    """`page_words(i)` (optional) gives the positioned words of page i; with it the named peer
    P/E table is read by position (only on pages that mention P/E and peers)."""
    found: list[Fact] = []
    for key, group, pattern, normalise in [*RULES, *TEXT_RULES]:
        matches: list[tuple[int, str, str | None, str]] = []
        for index, text in enumerate(pages):
            match = pattern.search(text)
            if match:
                value = normalise(match.group(group))
                if value == "":
                    continue  # a block with no readable name is not a finding
                status = FOUND if value is not None else NOT_DISCLOSED
                matches.append((index, one_line(match.group(0))[:160], value, status))
        if matches:

            def _rank(page_idx: int, current_key: str = key) -> int:
                return _page_rank(current_key, page_idx, pages[page_idx], sections)

            found.append(pick_primary_fact(key, matches, _rank))
    named = _named_peer_pe(pages, page_words) if page_words else []
    section_facts = [
        *(_with_printed_case(f, pages) for f in found),
        *extract_table_facts(pages),
        *extract_structural_facts(pages),
        *extract_offer_facts(pages),
        *extract_objects_facts(pages),
        *named,
    ]
    return merge_second_source(section_facts, extract_cover_facts(pages))


def merge_second_source(first: Sequence[Fact], second: Sequence[Fact]) -> list[Fact]:
    """Add a second source's facts. A key the first source left blank or missing takes the
    second source's FOUND value; otherwise the first stays primary and the second is kept as a
    non-primary candidate, so a later check can compare them. Nothing is dropped."""
    out = list(first)
    where = {f.key: i for i, f in reversed(list(enumerate(out)))}
    for fact in second:
        i = where.get(fact.key)
        if i is None:
            where[fact.key] = len(out)
            out.append(fact)
            continue
        current = out[i]
        if current.status == NOT_DISCLOSED and fact.status == FOUND:
            out[i] = replace(fact, candidates=(*_as_candidates(fact), *_demoted(current)))
        else:
            out[i] = replace(current, candidates=(*_as_candidates(current), *_demoted(fact)))
    return out


def _as_candidates(fact: Fact) -> tuple[PageCandidate, ...]:
    if fact.candidates:
        return fact.candidates
    return (PageCandidate(fact.page_index, fact.evidence, fact.value, fact.status, True),)


def _demoted(fact: Fact) -> tuple[PageCandidate, ...]:
    return tuple(replace(c, is_primary=False) for c in _as_candidates(fact))


_MAX_CONTINUATION_PAGES = 3


_NAME_KEYS = ("issuer.legal_name", "issuer.promoters")
_NAME_SEARCH_PAGES = 12


def _with_printed_case(fact: Fact, pages: Sequence[str]) -> Fact:
    """Page and quote stay on the cover; only the value takes the printed mixed-case spelling."""
    if fact.key not in _NAME_KEYS or fact.value is None:
        return fact
    fact = extend_wrapped_name(fact, pages)
    value = restore_printed_case(fact.value or "", pages, search_pages=_NAME_SEARCH_PAGES)
    return replace(fact, value=value)


def _named_peer_pe(pages: Sequence[str], page_words: Callable[[int], Sequence[Word]]) -> list[Fact]:
    """The first peer table found, plus its continuation on the next pages (a repeated heading)."""
    for index, text in enumerate(pages):
        if _PEER_PAGE.search(text) and _PE_WORD.search(text):
            facts = peer_pe_facts(page_words(index), index)
            if facts:
                return facts + _continued(pages, page_words, index + 1)
    return []


def _continued(
    pages: Sequence[str], page_words: Callable[[int], Sequence[Word]], start: int
) -> list[Fact]:
    facts: list[Fact] = []
    for index in range(start, min(start + _MAX_CONTINUATION_PAGES, len(pages))):
        more = peer_pe_facts(page_words(index), index) if _PE_WORD.search(pages[index]) else []
        if not more:
            break
        facts += more
    return facts
