"""Table rules: pre-Offer shareholding and the selling-shareholder table (P3.2 pass 3). No AI.

The subject (holder name) is kept as printed, minus footnote marks, and goes into the key in
brackets: `holding.pre_offer_shares[Ankit Kumar]`. Nothing is renamed to match any other list.
A holder row is read only inside its table: the rows start at a section heading that names the
promoters and ends in "(A)" and stop at a grand total "Total (A+...)". A section subtotal ("Total (B)",
"Sub-total (B)") is named by its section heading ("Promoter Group total (B)"). A row printed with
[●] cells is NOT_DISCLOSED.
"""

# ruff: noqa: E501

from __future__ import annotations

import re
from collections.abc import Sequence

from app.extract.facts_common import (
    BLANK,
    FOUND,
    NOT_DISCLOSED,
    Fact,
    one_line,
    pick_primary_fact,
    strip_marks,
)

TABLE_KEYS = (
    "holding.pre_offer_shares",
    "holding.pre_offer_pct",
    "offer.selling_shareholder_shares",
    "offer.weighted_avg_cost",
)
_SECTION = re.compile(r"^(?P<name>[A-Za-z][A-Za-z ,&'’-]*?)\s*\((?P<x>[A-E])\)\s*$")
_HOLDING_END = re.compile(r"^Total\s*\(\s*A\s*\+")
_SUBTOTAL = re.compile(r"^(?:Sub[- ]?total|Total)\s*\((?P<x>[A-E])\)$", re.I)
_HEADING = re.compile(r"\([A-E]\)\s*$")
_BLANK_ROW = re.compile(r"^(?P<name>.*?)\s*\[●\]\s+\[●\]")
_ROW = re.compile(
    r"^(?P<name>.*?)\s*(?P<shares>\d{1,3}(?:,\d{3})+|\d+)\s+(?:\d+\.\d{2}\s+)?(?P<pct>\d{1,3}\.\d{2})\s+(?:\[|\()"
)
_HOLDING_HEADER_START = re.compile(
    r"^(?:Name of (?:the )?Shareholder|Sr\.?\s*No\.?|S\.?\s*No\.?|Category)\b",
    re.I,
)
_HOLDING_HEADER_LINE = re.compile(
    r"^(?:Name of|Pre-Offer|Post-Offer|Number of|Face value|Equity\s+Shares|Equity$|Shares$|"
    r"per Equity|Share\s*\(₹\)|Percentage of|pre-Offer|post-Offer|"
    r"share capital|equity share|\(?on a fully|a fully diluted|diluted|"
    r"basis\)|capital\s*\(%\)\*?$|Sr\.?\s*No\.?|S\.?\s*No\.?|Category|\(%\)\*?)",
    re.I,
)
_SELLER_HEADER = re.compile(r"PER EQUITY SHARE\s*\(₹\)(?:\s*\(\d\))*")
_SELLER = re.compile(
    r"(?P<name>.+?) (?:Promoter Group|Promoter|Investor) Selling Shareholder "
    r"Up to (?P<shares>[\d,]+) Equity Shares of (?:face value of )?₹\s*\d+ each aggregating to "
    r"₹(?:\[●\]|[\d,.]+) million (?P<cost>Nil|Negligible|[\d,]+(?:\.\d+)?)\s*\^?"
)
_AUTH_TABLE_HINT = re.compile(
    r"(?:Number of Offered Shares|being offered in the Offer for Sale|Date of consent)",
    re.I,
)
_AUTH_HEADER_END = re.compile(
    r"(?:Date of corporate\s+(?:approval|authorisation)(?:\s*/\s*(?:authorisation|board\s+resolution))?|"
    r"Date of consent(?:\s+letter)?|Number of Offered Shares)",
    re.I,
)
_AUTH_STOP = re.compile(
    r"(?:Each of the Selling Shareholders|In-principle listing approvals|Prohibition by SEBI)",
    re.I,
)
_AUTH_ROW = re.compile(
    r"(?P<prefix>.+?)\s+Up to (?P<shares>\[●\]|[\d,]+)\s+Equity Shares\s+"
    r"(?:bearing|of)\s+face value\s+(?:of\s+)?₹\s*\d+\s+each",
    re.I,
)
_MONTH = (
    r"(?:January|February|March|April|May|June|July|August|" r"September|October|November|December)"
)
_AUTH_LEAD_NOISE = re.compile(
    rf"^(?:aggregating\s+(?:to|up to)\s+(?:₹\s*)?(?:\[●\]|[\d,.]+)\s+million\s*|"
    rf"Not applicable\s*|N\.?A\.?\s*|NA\s*|"
    rf"{_MONTH}\s+\d{{1,2}},?\s+\d{{4}}\s*|\d+\.\s*)+",
    re.I,
)
_COVER_PAGES = 3


def _holding_facts(
    name: str, shares: str | None, pct: str | None, index: int, line: str
) -> list[Fact]:
    evidence = one_line(line)[:160]
    if shares is None or pct is None:
        return [
            Fact(
                f"holding.pre_offer_shares[{name}]",
                None,
                index,
                evidence,
                NOT_DISCLOSED,
                period="pre-offer",
            ),
            Fact(
                f"holding.pre_offer_pct[{name}]",
                None,
                index,
                evidence,
                NOT_DISCLOSED,
                period="pre-offer",
            ),
        ]
    return [
        Fact(
            f"holding.pre_offer_shares[{name}]",
            shares.replace(",", ""),
            index,
            evidence,
            unit="shares",
            period="pre-offer",
        ),
        Fact(
            f"holding.pre_offer_pct[{name}]",
            pct,
            index,
            evidence,
            unit="percent",
            period="pre-offer",
        ),
    ]


def _start(line: str) -> re.Match[str] | None:
    section = _SECTION.match(line)
    if section and section.group("x") == "A" and "promoter" in section.group("name").lower():
        return section
    return None


def _holding(pages: Sequence[str]) -> list[Fact]:
    facts: list[Fact] = []
    sections: dict[str, str] = {}
    active = False
    in_header = False
    pending: list[str] = []
    for index, text in enumerate(pages):
        for line in text.splitlines():
            line = line.strip()
            if not line:
                continue
            if not active:
                start = _start(line)
                if start:
                    active, sections = True, {"A": one_line(start.group("name"))}
                continue
            if line.isdigit() and len(line) <= 4 and not pending:
                continue
            row = _ROW.match(line) or _BLANK_ROW.match(line)
            if row is None:
                section = _SECTION.match(line)
                if section:
                    in_header = False
                    sections[section.group("x")] = one_line(section.group("name"))
                elif _HOLDING_HEADER_START.match(line):
                    in_header, pending = True, []
                    continue
                elif in_header and _HOLDING_HEADER_LINE.match(line):
                    continue
                else:
                    in_header = False
                pending = [] if _HEADING.search(line) and not pending else [*pending, line]
                continue
            in_header = False
            name = strip_marks(one_line(" ".join([*pending, row.group("name")])))
            pending = []
            subtotal = _SUBTOTAL.match(name)
            if subtotal and subtotal.group("x") in sections:
                name = f"{sections[subtotal.group('x')]} total ({subtotal.group('x')})"
            if name:
                values = row.groupdict()
                facts += _holding_facts(name, values.get("shares"), values.get("pct"), index, line)
            if _HOLDING_END.match(name or line):
                return facts
    return facts


def _clean_auth_name(raw: str) -> str:
    cleaned = _AUTH_LEAD_NOISE.sub("", one_line(raw)).strip()
    return strip_marks(cleaned)


def _authority_sellers(text: str, index: int) -> list[tuple[str, int, str, str | None, str]]:
    if "Selling Shareholder" not in text or not _AUTH_TABLE_HINT.search(text):
        return []
    header_ends = [m.end() for m in _AUTH_HEADER_END.finditer(text)]
    if not header_ends:
        return []
    body = text[max(header_ends) :]
    stop = _AUTH_STOP.search(body)
    if stop:
        body = body[: stop.start()]
    flat = one_line(body)
    rows: list[tuple[str, int, str, str | None, str]] = []
    for match in _AUTH_ROW.finditer(flat):
        name = _clean_auth_name(match.group("prefix"))
        if not name or name.lower() == "total":
            continue
        raw_shares = match.group("shares")
        blank = raw_shares == BLANK
        value = None if blank else raw_shares.replace(",", "")
        status = NOT_DISCLOSED if blank else FOUND
        evidence = one_line(match.group(0))[:160]
        rows.append(
            (
                f"offer.selling_shareholder_shares[{name}]",
                index,
                evidence,
                value,
                status,
            )
        )
    return rows


def _sellers(pages: Sequence[str]) -> list[Fact]:
    share_matches: dict[str, list[tuple[int, str, str | None, str]]] = {}
    cost_matches: dict[str, list[tuple[int, str, str | None, str]]] = {}
    for index, text in enumerate(pages):
        header = _SELLER_HEADER.search(text)
        if header is not None and "Selling Shareholder" in text:
            flat = one_line(text[header.end() :])
            for match in _SELLER.finditer(flat):
                name = strip_marks(match.group("name"))
                evidence = match.group(0)[:160]
                share_matches.setdefault(f"offer.selling_shareholder_shares[{name}]", []).append(
                    (index, evidence, match.group("shares").replace(",", ""), FOUND)
                )
                cost_matches.setdefault(f"offer.weighted_avg_cost[{name}]", []).append(
                    (index, evidence, match.group("cost"), FOUND)
                )
        for key, page_idx, evidence, value, status in _authority_sellers(text, index):
            share_matches.setdefault(key, []).append((page_idx, evidence, value, status))
    out: list[Fact] = []
    for key, items in share_matches.items():
        out.append(pick_primary_fact(key, items, lambda p: 1 if p < _COVER_PAGES else 0))
    for key, items in cost_matches.items():
        out.append(pick_primary_fact(key, items, lambda p: 0))
    return out


def extract_table_facts(pages: Sequence[str]) -> list[Fact]:
    return [*_holding(pages), *_sellers(pages)]
