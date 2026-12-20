"""Text rules for issuer, lead managers, offices, valuation and materiality (P3.2 pass 3). No AI.

Same contract as `facts.RULES`: (key, group, pattern, normaliser). The first page that matches wins.
Values are printed text or digits as printed; nothing is derived or defaulted. Patterns follow the
document's own labels (headings such as "Registered Office"), not the values of any one RHP.
"""

# ruff: noqa: E501

from __future__ import annotations

import re
from collections.abc import Callable
from decimal import Decimal

from app.extract.facts_common import join_address, one_line

_ENTITY = re.compile(
    r"^([A-Z][\w&.,’'() -]*?(?i:Private Limited|Limited|LLP|Ltd\.?|Inc\.?))(?=\s|$)",
    re.M,
)
_EXCHANGE = re.compile(r"([A-Z][\w .&\s]+?)\s*\(“[A-Z]+”")


def _same(text: str) -> str:
    return text.strip()


def _money(text: str) -> str:
    return str(Decimal(text.replace(",", "")))


_SUFFIX_START = re.compile(
    r"^(?:\(India\)\s+)?(?:(?:Private|Company)\s+)*(?:Limited|LLP|Ltd\.?|Inc\.?)\b"
)
_SUFFIX_END = re.compile(r"(?:Limited|LLP|Ltd\.?|Inc\.?)\s*$")
_CONTACT = re.compile(r"e-?mail|tel(?:ephone)?\b|@|\d", re.I)
_MAX_NAME_LINES = 3
_MAX_NAME_LINE = 60
_MAX_NAME_WORDS_BEFORE = 4


def _join_wrapped_names(block: str) -> str:
    """Put a company name that wraps over up to three lines back on one line.

    A line that opens with the name ending ("Limited", "Private Limited") continues the name lines
    above it, as long as those lines carry no contact detail and are short.
    """
    lines = block.splitlines()
    out: list[str] = []
    for line in lines:
        if _SUFFIX_START.match(line.strip()):
            first = len(out)
            while (
                first > 0
                and len(out) - first < _MAX_NAME_LINES
                and not _CONTACT.search(out[first - 1])
                and not _SUFFIX_END.search(out[first - 1].strip())
                and 0 < len(out[first - 1].strip()) <= _MAX_NAME_LINE
            ):
                first -= 1
            if first < len(out):
                out[first:] = [" ".join([*(x.strip() for x in out[first:]), line.strip()])]
                continue
        prev = out[-1].strip() if out else ""
        if (
            _ENTITY.match(line.strip())
            and prev.endswith((")", "&", ","))
            and prev[:1].isupper()
            and len(prev.split()) <= _MAX_NAME_WORDS_BEFORE
            and not _CONTACT.search(prev)
            and not _SUFFIX_END.search(prev)
        ):  # "Beta Gamma (India)" / "Securities Private Limited"
            out[-1] = f"{prev} {line.strip()}"
            continue
        out.append(line)
    return "\n".join(out)


_PLAIN_NAME = re.compile(r"^[A-Z][A-Za-z&.'’ -]{2,40}$")
_MAX_PLAIN_NAME_WORDS = 5
# A header row ("Name ... Logo Contact Person Email ...") is not contact detail: the line under it
# is a person when the firm is only a logo.
_HEADER_LINE = re.compile(r"\bName\b.*\bContact\s+Person\b", re.I)


def _is_plain_name(prev: str, line: str, following: str) -> bool:
    """A suffix-less name: alone on its line, right after contact detail, right before contact detail."""
    text = line.strip()
    return bool(
        _PLAIN_NAME.match(text)
        and len(text.split()) <= _MAX_PLAIN_NAME_WORDS
        and not _HEADER_LINE.search(prev)
        and _CONTACT.search(prev)
        and _CONTACT.search(following)
    )


def _entities(block: str) -> str:
    """Company names in a table block: a line that starts with a name ending in Limited, LLP, Ltd or Inc.

    A name with no such ending is read only when it stands alone between two contact lines.
    """
    lines = _join_wrapped_names(block).splitlines()
    names: list[str] = []
    for i, line in enumerate(lines):
        match = _ENTITY.match(line)
        if match:
            names.append(one_line(match.group(1)))
        elif 0 < i < len(lines) - 1 and _is_plain_name(lines[i - 1], line, lines[i + 1]):
            names.append(one_line(line))
    return "; ".join(dict.fromkeys(names))  # a name printed in a logo row and a contact row: once


def _promoters(text: str) -> str:
    return "; ".join(p.strip() for p in re.split(r",\s*|\s+AND\s+", text) if p.strip())


def _exchanges(text: str) -> str:
    return "; ".join(one_line(m.group(1)) for m in _EXCHANGE.finditer(text.split("being ", 1)[-1]))


def _label_block(label: str, *stops: str) -> re.Pattern[str]:
    """The lines under a heading line, up to a line that starts with one of the stop words."""
    stop = "|".join(re.escape(s) for s in stops)
    return re.compile(rf"\n{label}\s*\n((?:(?!{stop})[^\n]*\n)+)")


_REPORT_LEAD = re.compile(
    r"^(?:an?\s+)?(?:Independent\s+)?(?:Market\s+)?"
    r"(?:Assessment|Report|Study|Analysis|Overview|Review)\s+(?:of|on)\s+(?:the\s+)?"
    r"(?:Global\s+(?:and\s+(?:Indian|India)\s+)?)?(?:(?:Indian|India)\s+)?",
    re.I,
)
_REPORT_TAIL = re.compile(r"\s+Industry(?:\s+in\s+India)?(?:\s+Report)?$", re.I)


def _industry(title: str) -> str:
    """The subject of a commissioned industry report title: lead words and 'Industry' dropped."""
    text = one_line(title)
    subject = _REPORT_TAIL.sub("", _REPORT_LEAD.sub("", text)).strip()
    return subject or text


def _lot(text: str) -> str | None:
    return None if text.strip() == "[●]" else text.replace(",", "")


_UNTIL = (
    "For details",
    "Corporate identity",
    "Registered Office",
    "Corporate Office",
    "Address of",
)
TEXT_RULES: list[tuple[str, int, re.Pattern[str], Callable[[str], str | None]]] = [
    ("issue.lot_size", 1, re.compile(r"(?:Bid\s+Lot|minimum\s+Bid\s+Lot)(?:\s+size)?\s*(?:of|is|:)?\s*(\[●\]|\d[\d,]*)\s+Equity\s+Shares", re.I), _lot),
    ("issuer.industry", 1, re.compile(r"industry\s+report\s+titled\s*[“\"]([^”\"]{5,200})[”\"]", re.I), _industry),
    ("issuer.legal_name", 1, re.compile(r"(?:^|\n)[ \t]*([A-Z][A-Z0-9 &.,'’()-]{2,}(?: LIMITED| LLP))(?:[ \t]+\((?i:formerly)[^\n]*\))?[ \t\r]*(?:\n\s*(?:\((?i:formerly)(?:[^()]|\([^()]*\))*\)\s*\n\s*)?|\s+)\(?(?i:CORPORATE IDENTI(?:TY|FICATION) NUMBER|CIN\b)"), _same),
    ("issuer.legal_name", 1, re.compile(r"(?:^|\n)[ \t]*((?=[^\n]*[a-z])(?:[A-Z][A-Za-z0-9&.,'’()-]*[ \t]+){1,8}(?:(?<!Private )(?<!PRIVATE )Limited|LLP))(?:[ \t]+\((?i:formerly)[^\n]*\))?[ \t\r]*(?:\n\s*(?:\((?i:formerly)(?:[^()]|\([^()]*\))*\)\s*\n\s*)?|\s+)\(?(?i:CORPORATE IDENTI(?:TY|FICATION) NUMBER|CIN\b)"), _same),
    ("issue.type", 1, re.compile(r"(?m)^[ \t]*((?:\d{1,3}% )?(?:Book Buil(?:t|ding)|Fixed Price) (?:Offer|Issue))\s*$"), _same),
    ("issuer.promoters", 1, re.compile(r"(?:OUR PROMOTERS?:|THE PROMOTERS? OF (?:OUR|THE) COMPANY (?:IS|ARE))\s*([^\n]+)"), _promoters),
    ("issue.designated_stock_exchange", 1, re.compile(r"\b([A-Z]{2,6}) is the Designated Stock Exchange"), _same),
    ("issuer.listing_exchanges", 0, re.compile(r"being [A-Z][\w .&\s]+?\s*\(“[A-Z]+”\) and [A-Z][\w .&\s]+?\s*\(“[A-Z]+”"), _exchanges),
    ("issuer.brlm", 1, re.compile(r"(?mi)^(?:DETAILS OF THE )?(?:BOOK RUNNING )?LEAD MANAGER(?:\(S\)|S)?(?: TO THE (?:ISSUE|OFFER))?(?![^\n]*REGISTRAR)[^\n]*\n(.{0,1500}?)^(?:DETAILS OF THE )?(?:REGISTRARS? TO THE (?:OFFER|ISSUE)|SYNDICATE MEMBERS?\b|BANKERS? TO THE |(?:LEGAL|DOMESTIC LEGAL|INTERNATIONAL LEGAL) (?:COUNSEL|ADVISORS?)\b|STATUTORY AUDITORS?\b|SPONSOR BANKS?\b)", re.S), _entities),
    ("issuer.registered_office", 1, _label_block("Registered Office", *_UNTIL), join_address),
    ("issuer.corporate_office", 1, _label_block("Corporate Office", *_UNTIL), join_address),
    ("issuer.roc", 1, re.compile(r"Address of the RoC\s*\n[^\n]*\n(Registrar of Companies, [^\n]+)"), _same),
    ("issuer.compliance_officer", 1, re.compile(r"Company Secretary and Compliance Officer\s*\n([A-Z][A-Za-z .’'-]+?)\s*\n"), _same),
    ("issuer.statutory_auditor", 1, re.compile(r"namely,\s*(.+?)\s*\n(?=[A-Z]\w+(?: \w+){0,3} (?:The|Our|Any|Such|Unless)\b)", re.S), one_line),
    ("valuation.eps_basic_weighted_avg", 1, re.compile(r"Weighted Average\s+(\(?[\d.]+\)?)\s+\(?[\d.]+\)?\s*\n#As certified"), _same),
    ("valuation.eps_diluted_weighted_avg", 1, re.compile(r"Weighted Average\s+\(?[\d.]+\)?\s+(\(?[\d.]+\)?)\s*\n#As certified"), _same),
    ("valuation.ronw_weighted_avg", 1, re.compile(r"RoNW \(%\)# Weight#.{0,300}?Weighted Average\s+([\d.]+)\s*\n", re.S), _same),
    ("legal.materiality_turnover_2pct", 1, re.compile(r"2% of the turnover for Fiscal \d{4}[^₹]*?₹\s*([\d,.]+) million", re.S), _money),
    ("legal.materiality_networth_2pct", 1, re.compile(r"2% of the net worth as at [A-Za-z]+ \d+, \d{4}[^₹]*?₹\s*([\d,.]+) million", re.S), _money),
    ("legal.materiality_pat_5pct_avg", 1, re.compile(r"5% of the average of the\s+absolute value of the profit/loss after tax[^₹]*?₹\s*([\d,.]+) million", re.S), _money),
    ("legal.material_creditor_threshold", 1, re.compile(r"(?:material creditors.{0,180}?(?:i\.e\.|exceeds).{0,80}?which is|considered\s+[‘'\"`]?material[’'\"`]?\s+if\s+the\s+amount\s+due.{0,100}?(?:exceeds|exceeding)|materiality policy.{0,160}?(?:exceeds|exceeding))\s*₹\s*([\d,.]+)\s*million", re.I | re.S), _money),
]  # fmt: skip
