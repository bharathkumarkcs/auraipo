"""Cover-page facts read by the layout SEBI fixes for every offer document (ACCURACY_PLAN WS3.4).

ICDR Schedule VI puts the same blocks on the cover of every DRHP, RHP and prospectus:
"DETAILS OF THE OFFER TO (THE) PUBLIC" (type, fresh issue size, offer for sale size, total size)
and "REGISTRAR TO THE OFFER". These rules follow those headings, not one issuer's sentences.
A cell printed as [●] gives NOT_DISCLOSED; a table whose type and cells disagree gives nothing.
Amounts are normalised to INR million with Decimal (1 crore = 10 million; 1 lakh = 0.1 million).
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from decimal import Decimal

from app.extract.facts_common import BLANK, FOUND, NOT_DISCLOSED, Fact, one_line

COVER_KEYS = (
    "issue.fresh_issue_amount",
    "issue.fresh_shares",
    "issue.ofs_value",
    "issue.ofs_shares",
    "issue.total_size_gross",
    "issuer.registrar",
    "issuer.brlm",
)
_COVER_PAGES = 3
_MILLION = "INR million"
_TO_MILLION = {"million": Decimal(1), "crore": Decimal(10), "lakh": Decimal("0.1")}

# "DETAILS OF THE OFFER TO THE PUBLIC", or a shorter SME heading ("DETAILS OF THE ISSUE", "DETAILS
# OF OFFER TO PUBLIC, ...") when the table's "Type" header row follows on the next line.
_TABLE_HEAD = re.compile(
    r"DETAILS\s+OF\s+THE\s+(?:OFFER|ISSUE)\s+TO\s+(?:THE\s+)?PUBLIC"
    r"|DETAILS\s+OF\s+(?:THE\s+)?(?:OFFER|ISSUE)(?:\s+TO\s+(?:THE\s+)?PUBLIC)?[^\n]*\n\s*TYPE\b",
    re.I,
)
_HEAD_END = re.compile(
    r"ELIGIBILITY\s+AND\s+(?:SHARE\s+)?RESERVATIONS?|TOTAL\s+(?:OFFER|ISSUE)\s+SIZE",
    re.I,
)
_TABLE_END = re.compile(
    r"(?:This|The)\s+(?:Offer|Issue)\s+is\s+being\s+made|DETAILS\s+OF\s+THE\s+(?:PROMOTER\s+)?"
    r"SELLING|RISKS?\s+IN\s+RELATION",
    re.I,
)
_NOT_APPLICABLE = r"Not\s+applicable|\bNil\b|\bN\.\s?A\.?(?=\s)|\bNA\b(?=\s)"
_CELL = re.compile(
    rf"(?P<na>{_NOT_APPLICABLE})"
    r"|(?:Up\s+to\s+)?(?P<shares>\[●\]|\d[\d,]*)\s+Equity\s+Shares\b.{0,160}?"
    r"aggregating\s+(?:up\s+)?to\s*₹\s*(?P<amount>\[●\]|\d[\d,]*(?:\.\d+)?)\s*"
    r"(?P<unit>million|crores?|lakhs?|lacs?)\b",
    re.I | re.S,
)


def extract_cover_facts(pages: Sequence[str]) -> list[Fact]:
    """Offer-size table and registrar from the first cover pages; nothing when absent."""
    facts: list[Fact] = []
    for index, text in enumerate(pages[:_COVER_PAGES]):
        if not any(f.key.startswith("issue.") for f in facts):
            facts += _offer_table(text, index)
        two = _two_column(text, index)
        facts += [f for f in two if not any(g.key == f.key for g in facts)]
        if not any(f.key == "issuer.registrar" for f in facts):
            facts += _registrar(text, index)
    return facts


def _offer_table(text: str, page: int) -> list[Fact]:
    head = _TABLE_HEAD.search(text)
    if head is None:
        return []
    body = text[head.end() :]
    end = _TABLE_END.search(body)
    body = body[: end.start()] if end else body[:1500]
    header_ends = list(_HEAD_END.finditer(body))
    if not header_ends:
        return []
    rest = body[header_ends[-1].end() :]
    cells = list(_CELL.finditer(rest))
    if len(cells) != 3:
        return []
    kind = one_line(rest[: cells[0].start()]).lower()
    has_fresh, has_ofs = "fresh" in kind, "offer for sale" in kind
    fresh, ofs, total = cells
    if not (has_fresh or has_ofs) or has_fresh != (fresh.group("na") is None):
        return []
    if has_ofs != (ofs.group("na") is None) or total.group("na") is not None:
        return []
    return [
        *_cell_facts(fresh, "issue.fresh_shares", "issue.fresh_issue_amount", page),
        *_cell_facts(ofs, "issue.ofs_shares", "issue.ofs_value", page),
        _amount_fact("issue.total_size_gross", total, page),
    ]


def _cell_facts(cell: re.Match[str], shares_key: str, amount_key: str, page: int) -> list[Fact]:
    evidence = one_line(cell.group(0))[:160]
    if cell.group("na") is not None:
        return [
            Fact(shares_key, "0", page, evidence, FOUND, unit="shares"),
            Fact(amount_key, "0", page, evidence, FOUND, unit=_MILLION),
        ]
    shares = cell.group("shares")
    shares_fact = (
        Fact(shares_key, None, page, evidence, NOT_DISCLOSED)
        if shares == BLANK
        else Fact(shares_key, shares.replace(",", ""), page, evidence, FOUND, unit="shares")
    )
    return [shares_fact, _amount_fact(amount_key, cell, page)]


def _amount_fact(key: str, cell: re.Match[str], page: int) -> Fact:
    evidence = one_line(cell.group(0))[:160]
    amount = cell.group("amount")
    if amount == BLANK:
        return Fact(key, None, page, evidence, NOT_DISCLOSED)
    unit = cell.group("unit").lower().rstrip("s").replace("lac", "lakh")
    million = Decimal(amount.replace(",", "")) * _TO_MILLION[unit]
    return Fact(key, str(million), page, evidence, FOUND, unit=_MILLION)


_REGISTRAR_HEAD = re.compile(r"REGISTRARS?\s+TO\s+THE\s+(?:OFFER|ISSUE)\b", re.I)
_REGISTRAR_END = re.compile(
    r"BID\s*/\s*(?:OFFER|ISSUE)|(?:OFFER|ISSUE)\s+(?:PROGRAMME|PERIOD|OPENS)", re.I
)
_HEADER_ROW = re.compile(
    r"^\s*(?:NAME|Name)\b.*?(?:E-?MAIL|TELEPHONE|PHONE)(?:\s+ID)?(?:\s*(?:&|AND)\s*(?:E-?MAIL|TELEPHONE))?\s+",
    re.I,
)
_ENTITY = re.compile(
    r"([A-Z][\w&.,’' -]*?(?i:Private\s+Limited|Limited|LLP|Ltd\.?))" r"(\s*\((?i:formerly)[^)]*\))?"
)


_TWO_COLUMN_HEAD = re.compile(
    r"(?m)^\s*BOOK\s+RUNNING\s+LEAD\s+MANAGERS?\s+REGISTRARS?\s+TO\s+THE\s+(?:OFFER|ISSUE)\s*$",
    re.I,
)
_LINE_ENTITY = re.compile(
    r"(?m)^\s*([A-Z][\w&.,’' -]*?(?i:Private\s+Limited|Limited|LLP|Ltd\.?))\s*$"
)


def _two_column(text: str, page: int) -> list[Fact]:
    """Lead manager and registrar printed one after the other under a joint heading.

    Read only when exactly two company-name lines follow: the first is the lead manager, the
    second the registrar. Any other count gives nothing, because the columns cannot be told apart.
    """
    head = _TWO_COLUMN_HEAD.search(text)
    if head is None:
        return []
    names = [
        one_line(m.group(1)) for m in _LINE_ENTITY.finditer(text[head.end() : head.end() + 1500])
    ]
    if len(names) < 2:
        return []
    quote = one_line(head.group(0))[:160]
    return [
        Fact("issuer.brlm", names[0], page, quote, FOUND),
        Fact("issuer.registrar", names[1], page, quote, FOUND),
    ]


def _registrar(text: str, page: int) -> list[Fact]:
    head = _REGISTRAR_HEAD.search(text)
    if head is None:
        return []
    block = text[head.end() : head.end() + 600]
    end = _REGISTRAR_END.search(block)
    flat = one_line(block[: end.start()] if end else block)
    flat = _HEADER_ROW.sub("", flat, count=1)
    name = _ENTITY.search(flat)
    if name is None:
        return []
    value = one_line(name.group(1) + (name.group(2) or ""))
    return [
        Fact(
            "issuer.registrar",
            value,
            page,
            one_line(head.group(0) + " " + flat)[:160],
            FOUND,
        )
    ]


_REVISED_FRESH = re.compile(
    r"Fresh\s+Issue(?:\s+size)?\s+(?:has\s+been|was|is|stands)\s+"
    r"(?:revised|reduced|increased|modified|changed)\s+(?:from\s+[^.]{0,200}?\s+)?to\s+"
    r"(?:up\s+to\s+)?(?P<shares>\d[\d,]*)\s+Equity\s+Shares\b[^.₹]{0,160}?"
    r"aggregating\s+(?:up\s+)?to\s*₹\s*(?P<amount>\d[\d,]*(?:\.\d+)?)\s*"
    r"(?P<unit>million|crores?|lakhs?|lacs?)\b",
    re.I | re.S,
)


def revised_fresh_facts(pages: Sequence[str]) -> list[Fact]:
    """The Fresh Issue size a notice or paragraph says was revised. It replaces the original size
    on the cover; the quote keeps the word "revised" so a reader sees why the figure changed."""
    for index, text in enumerate(pages):
        match = _REVISED_FRESH.search(text)
        if match is None:
            continue
        evidence = one_line(match.group(0))[:160]
        unit = match["unit"].lower().rstrip("s").replace("lac", "lakh")
        amount = match["amount"].replace(",", "")
        shares = match["shares"].replace(",", "")
        value = amount if unit == "million" else str(Decimal(amount) * _TO_MILLION[unit])
        return [
            Fact("issue.fresh_shares", shares, index, evidence, FOUND, unit="shares"),
            Fact("issue.fresh_issue_amount", value, index, evidence, FOUND, unit=_MILLION),
        ]  # fmt: skip
    return []
