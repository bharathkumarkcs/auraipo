"""Structural fact rules (P3.2): positions and printed structure only, never a holder name or value.

- Shareholding pattern (SEBI summary table): category rows "(A) ...", "(B) ..." and "Total" are read
  by the standard roman-numeral column order (III) holders, (IV) fully paid shares, (V) partly paid,
  (VI) depository receipts, (VII) total, (VIII) % of total shares. A row is read only when
  (VII) = (IV) + (V) + (VI); a split or misread row is skipped, never guessed.
- Non-promoter lock-in (Regulation 17 sentence), industry peer P/E summary rows, and the board
  (SME or main board) from the listing venue on the cover pages.
A printed [●] gives NOT_DISCLOSED with no value.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from app.extract.facts_common import (
    BLANK,
    FOUND,
    NOT_DISCLOSED,
    Fact,
    fact_unit,
    one_line,
    pick_primary_fact,
)
from app.extract.facts_ratios import extract_ratio_facts
from app.reading.numbers import parse_number

COVER_PAGES = 3
STRUCTURAL_KEYS = (
    "cap.promoter_pre_pct",
    "cap.pre_issue_shares",
    "lockin.non_promoter_pre_offer",
    "valuation.peer_pe_highest",
    "valuation.peer_pe_lowest",
    "valuation.peer_pe_average",
    "issuer.board",
    "ratio.ronw_disclosed",
    "ratio.roe_disclosed",
    "ratio.nav_per_share_disclosed",
)
# The summary table prints roman column labels; "(VIII)" may be split: (IV) or (VIII) + "Category".
_PATTERN_PAGE = re.compile(r"\((?:IV|VIII)\)")
_CATEGORY_WORD = re.compile(r"\bCategor", re.I)
_CATEGORY = re.compile(r"^\((?P<code>A|B|C1|C2|C)\)\s*(?P<rest>.*)$")
_TOTAL = re.compile(r"^Total\s+(?P<rest>\d.*)$")
_CELL = re.compile(r"^(?:\[●\]|[-–—]|\(?\d[\d,]*(?:\.\d+)?%?\)?)$")
_GLUE = re.compile(r"^[a-z]\b")  # "Promoter" + "s and" -> "Promoters and"
_DASHES = {"-", "–", "—"}
_LOCKIN = re.compile(
    r"locked[- ]?\s*in for a period of (?P<n>\w+) months from the date of Allotment",
    re.I,
)
_NON_PROMOTER = re.compile(r"entire pre-?\s*Offer|other than (?:our|the) Promoter", re.I)
_PE_PAGE = re.compile(r"P\s*/\s*E\b")
_OTHER_RATIO = re.compile(r"P\s*/\s*B\b|EV\s*/|Price\s+to\s+Book|RoNW|NAV\b", re.I)
_PE_ROW = re.compile(r"^(?P<which>Highest|Lowest|Average)\s+(?P<value>\[●\]|\d+(?:\.\d+)?)\s*$")
_SME = re.compile(r"listed on the SME Platform|SME Exchange|NSE Emerge|BSE SME", re.I)
_MAIN = re.compile(
    r"listed on the Stock Exchanges?\b.{0,40}(?:BSE|National Stock Exchange)"
    r"|Regulation\s+6\([12]\)",
    re.I,
)
_PE_KINDS = ("highest", "lowest", "average")
_WORDS = {"one": 1, "three": 3, "six": 6, "twelve": 12, "eighteen": 18}


def _amount(cell: str) -> Decimal | None:
    if cell in _DASHES:
        return Decimal(0)  # identity check only: a dash prints no shares in that column
    parsed = parse_number(cell.rstrip("%"))
    return parsed.value if parsed else None


def _repair(tokens: list[str]) -> list[str]:
    """Join a number split over two lines ("1,40,27,93" + "0") when only the join is valid."""
    out: list[str] = []
    for token in tokens:
        if out and token.isdigit() and _amount(out[-1]) is None and _amount(out[-1] + token):
            out[-1] += token
        else:
            out.append(token)
    return out


def _split(text: str) -> tuple[list[str], list[str]]:
    words = text.split()
    first = next((i for i, w in enumerate(words) if _CELL.match(w)), len(words))
    return words[:first], words[first:]


def _name(parts: list[str]) -> str:
    name = ""
    for part in parts:
        glue = bool(name) and name[-1].isalpha() and bool(_GLUE.match(part))
        name = f"{name}{part}" if glue else f"{name} {part}".strip()
    return one_line(name)


@dataclass
class _Category:
    code: str
    page: int
    name_parts: list[str] = field(default_factory=list)
    cells: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)

    def add(self, line: str) -> None:
        words, cells = _split(line)
        if words and not self.cells:
            self.name_parts.append(" ".join(words))
        self.cells += cells
        self.lines.append(line)

    def facts(self) -> list[Fact]:
        cells = _repair(self.cells)
        if len(cells) < 6:
            return []
        iv, v, vi, vii, pct = (_amount(c) for c in cells[1:6])
        if iv is None or v is None or vi is None or vii is None or pct is None:
            return []
        if iv + v + vi != vii or not vii:
            return []
        evidence = one_line(" ".join(self.lines))[:160]
        shares, percent = str(int(vii)), cells[5].rstrip("%")
        if self.code == "TOTAL":
            return [
                Fact(
                    "cap.pre_issue_shares",
                    shares,
                    self.page,
                    evidence,
                    unit="shares",
                    period="pre-offer",
                )
            ]
        subject = f"{_name(self.name_parts)} ({self.code})"
        facts = [
            Fact(
                f"holding.pre_offer_shares[{subject}]",
                shares,
                self.page,
                evidence,
                unit="shares",
                period="pre-offer",
            ),
            Fact(
                f"holding.pre_offer_pct[{subject}]",
                percent,
                self.page,
                evidence,
                unit="percent",
                period="pre-offer",
            ),
        ]
        if self.code == "A":
            facts.append(
                Fact(
                    "cap.promoter_pre_pct",
                    percent,
                    self.page,
                    evidence,
                    unit="percent",
                    period="pre-offer",
                )
            )
        return facts


def _pattern_rows(text: str, page: int) -> list[_Category]:
    rows: list[_Category] = []
    for raw in text.splitlines():
        line = raw.strip()
        category, total = _CATEGORY.match(line), _TOTAL.match(line)
        if category:
            rows.append(_Category(category.group("code"), page, lines=[line]))
            rows[-1].add(category.group("rest"))
            rows[-1].lines.pop()
        elif total:
            rows.append(_Category("TOTAL", page, lines=[line]))
            rows[-1].add(total.group("rest"))
            rows[-1].lines.pop()
        elif rows:
            rows[-1].add(line)
    return rows


def _shareholding_pattern(pages: Sequence[str]) -> list[Fact]:
    for index, text in enumerate(pages):
        if _PATTERN_PAGE.search(text) and _CATEGORY_WORD.search(text):
            facts = [f for row in _pattern_rows(text, index) for f in row.facts()]
            if facts:
                return facts
    return []


def _lock_in(pages: Sequence[str]) -> list[Fact]:
    for index, text in enumerate(pages):
        for sentence in re.split(r"(?<=\.)\s+", one_line(text)):
            match = _LOCKIN.search(sentence)
            if not match or not _NON_PROMOTER.search(sentence) or "in excess of" in sentence:
                continue
            n = match.group("n").lower()
            months = _WORDS.get(n) or (int(n) if n.isdigit() else None)
            if months:
                value = f"{months} months from Allotment"
                return [Fact("lockin.non_promoter_pre_offer", value, index, sentence[:160])]
    return []


def _pe_rows(text: str, index: int) -> list[Fact]:
    """Rows of the P/E block only: from the first P/E line up to another ratio's heading; the
    first row of each kind wins."""
    facts: list[Fact] = []
    seen: set[str] = set()
    inside = index < 0  # a continuation page starts inside the block
    for line in text.splitlines():
        if _PE_PAGE.search(line):
            inside = True
        elif inside and _OTHER_RATIO.search(line):
            break
        row = _PE_ROW.match(line.strip()) if inside else None
        if row and row.group("which").lower() not in seen:
            seen.add(row.group("which").lower())
            key = f"valuation.peer_pe_{row.group('which').lower()}"
            blank = row.group("value") == BLANK
            status = NOT_DISCLOSED if blank else FOUND
            facts.append(
                Fact(
                    key,
                    None if blank else row.group("value"),
                    index,
                    line.strip(),
                    status,
                    unit=fact_unit(key, status),
                )
            )
    return facts


def _peer_pe(pages: Sequence[str]) -> list[Fact]:
    """Highest / Lowest / Average rows on a P/E page; rows missing there may continue on the
    next page (a table broken across a page end)."""
    for index, text in enumerate(pages):
        if not _PE_PAGE.search(text):
            continue
        facts = _pe_rows(text, index)
        if not facts:
            continue
        if len(facts) < len(_PE_KINDS) and index + 1 < len(pages):
            seen = {f.key for f in facts}
            more = _pe_rows(pages[index + 1], -1)
            facts += [
                Fact(
                    f.key,
                    f.value,
                    index + 1,
                    f.evidence,
                    f.status,
                    unit=f.unit,
                    period=f.period,
                    basis=f.basis,
                )
                for f in more
                if f.key not in seen
            ]
        return facts
    return []


def _board(pages: Sequence[str]) -> list[Fact]:
    cover = [one_line(t) for t in pages[:COVER_PAGES]]
    for board, pattern in (("SME", _SME), ("MAINBOARD", _MAIN)):
        matches = [
            (index, match.group(0)[:160], board, FOUND)
            for index, text in enumerate(cover)
            if (match := pattern.search(text))
        ]
        if matches:
            return [pick_primary_fact("issuer.board", matches, lambda p: p)]
    return []


def extract_structural_facts(pages: Sequence[str]) -> list[Fact]:
    return [
        *_shareholding_pattern(pages),
        *_lock_in(pages),
        *_peer_pe(pages),
        *_board(pages),
        *extract_ratio_facts(pages),
    ]
