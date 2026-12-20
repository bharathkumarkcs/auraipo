"""Contingent liabilities: the PRINTED total, else the printed components labelled as calculated.

Rules only, no AI, no company name. The table is found by its "Particulars" header (dates may wrap
over lines and print as "March 31, 2026" or "31-03-2026"). A total printed inside the contingent
block is the answer. A grand total printed after a commitments block counts only when every
commitment line is nil. With no usable total, the Schedule III sub-heads (claims not acknowledged as
debt, guarantees, other money for which the company is contingently liable) are added up and the
result is labelled "calculated, for review"; an unrecognised row stops that. Nothing printed,
nothing shown. A sum is never presented as a printed fact.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.extract.facts_common import FOUND, Fact, one_line
from app.extract.facts_ratios import MONTHS
from app.reading.periods import split_header_dates

KEY = "fin.contingent_liabilities"
CALCULATED = "calculated, for review"
SCOPE_NOT_STATED = "scope not stated"
_TABLE_LINES = 70  # how far below "Particulars" the rows may run
_HEADER_LINES = 16  # five period columns may wrap over thirteen lines
_MONTH_NAMES = "|".join(MONTHS)
_NAMED_DATE = re.compile(
    rf"(?P<m>{_MONTH_NAMES})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s*(?P<y>\d{{4}})",
    re.I,
)
_NUMERIC_DATE = re.compile(r"(?<![\d.])(?P<d>\d{1,2})[-./](?P<m>\d{1,2})[-./](?P<y>\d{4})(?![\d.])")
_ABBREV_DATE = re.compile(
    r"(?<![\w.])(?P<d>\d{1,2})[-/ ](?P<m>[A-Za-z]{3})[-/ ](?P<y>(?:19|20)?\d{2})(?![\w.])"
)
_AMOUNT = r"\(?-?\d[\d,]*(?:\.\d+)?%?\)?"
_NIL = r"(?:-|–|—|nil|n\.?a\.?)"
_TOKEN = rf"(?:{_AMOUNT}|{_NIL})"
_ROW = re.compile(rf"^(?P<label>.*?)\s*(?P<vals>(?:{_TOKEN}\s+)*{_TOKEN})\s*$", re.I)
_TOTAL = re.compile(r"^(?:grand\s+)?total\b|^sub[- ]?total\s+(?:of\s+)?contingenc", re.I)
_SHARE_OF = re.compile(
    r"percent|%|\bratio\b|\bas\s+a\s+share\b", re.I
)  # "total ... as % of net worth"
_COMBINED_TOTAL = re.compile(r"^(?:grand\s+)?total\s*\(\s*[a-z]\s*\+", re.I)
_COMMITMENTS = re.compile(r"^(?:[ivx]+\.?\s*)?(?:[a-z]+\s+)?commitments?\b", re.I)
_END = re.compile(r"^(?:(?i:notes?\b|\*|for further\b|\(?the remainder\b)|\d{1,2}\s+[A-Z][a-z])")
_SUBHEADS = (
    re.compile(
        r"claims?\s+against\s+(?:the|our)\s+(?:company|group|issuer)\b(?:\s*\([^)]{0,60}\))?"
        r"\s+not\s+acknowledg\w*\s+as\s+debts?",
        re.I,
    ),
    re.compile(r"guarantees?\b", re.I),
    re.compile(
        r"other\s+money\s+for\s+which\s+the\s+(?:company|group|issuer)\s+is\s+contingently\s+liable",
        re.I,
    ),
)
_UNITS = (
    (re.compile(r"\blakhs?\b|\blacs?\b", re.I), "INR lakh"),
    (re.compile(r"\bmillions?\b|\bmn\b", re.I), "INR million"),
    (re.compile(r"\bcrores?\b", re.I), "INR crore"),
)


@dataclass(frozen=True)
class _Row:
    label: str
    values: tuple[str, ...]  # tokens as printed, "-" for nil
    text: str


def _dates(header: str) -> list[str]:
    found: list[tuple[int, str]] = []
    for m in _NAMED_DATE.finditer(header):
        found.append((m.start(), _iso(m["y"], MONTHS[m["m"].lower()], m["d"])))
    for m in _NUMERIC_DATE.finditer(header):
        found.append((m.start(), _iso(m["y"], int(m["m"]), m["d"])))
    for m in _ABBREV_DATE.finditer(header):
        month = MONTHS.get(_full_month(m["m"]))
        year = m["y"] if len(m["y"]) == 4 else f"20{m['y']}"
        if month is not None:
            found.append((m.start(), _iso(year, month, m["d"])))
    printed = [iso for _, iso in sorted(found) if iso]
    split = [d.isoformat() for d in split_header_dates(header)]  # month line, then a year line
    return split if len(split) > len(printed) else printed


def _full_month(abbrev: str) -> str:
    return next((name for name in MONTHS if name.startswith(abbrev.lower())), "")


def _iso(year: str, month: int, day: str) -> str:
    try:
        return date(int(year), month, int(day)).isoformat()
    except ValueError:
        return ""


def _unit(context: str) -> str:
    for pattern, label in _UNITS:
        if pattern.search(context):
            return label
    return ""


def _is_nil(token: str) -> bool:
    return re.fullmatch(_NIL, token, re.I) is not None


def _decimal(token: str) -> Decimal:
    negative = token.startswith("(") or token.startswith("-")
    value = Decimal(token.strip("()-").replace(",", ""))
    return -value if negative else value


_STRAY_AMOUNT = re.compile(r"\d[\d,]*\.\d{2}")


def _rows(lines: Sequence[str], columns: int, paired: bool = False) -> list[_Row] | None:
    """Table rows below the header: wrapped labels are joined to the value line that ends them.
    None when a line carries an amount but not one per period column (the table is not clear).
    `paired`: each period prints an amount then its percentage of net worth; amounts are kept.
    """
    rows: list[_Row] = []
    pending: list[str] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        if _END.match(line):
            break
        match = _ROW.match(line)
        values = tuple(match["vals"].split()) if match else ()
        if paired and len(values) == 2 * columns:
            values = values[0::2]
        if match is None or len(values) != columns:
            if _STRAY_AMOUNT.search(line):
                if any(_TOTAL.match(r.label) and not _SHARE_OF.search(r.label) for r in rows):
                    break  # the printed total is in: text after the table is not part of it
                return None
            pending.append(line)
            continue
        label = one_line(" ".join([*pending, match["label"]]))
        rows.append(_Row(label, values, one_line(" ".join([*pending, line]))))
        pending = []
    return rows


def _split(
    rows: Sequence[_Row],
) -> tuple[list[_Row], list[_Row], _Row | None, _Row | None]:
    """(contingent rows, commitment rows, total printed in the contingent block, grand total after
    the commitments block), in print order."""
    contingent: list[_Row] = []
    commitments: list[_Row] = []
    block_total: _Row | None = None
    grand_total: _Row | None = None
    in_commitments = False
    for row in rows:
        if _COMMITMENTS.match(row.label):
            in_commitments = True
        if _TOTAL.match(row.label) and not _SHARE_OF.search(row.label):
            if in_commitments:
                grand_total = grand_total or row
            elif block_total is None or (
                _COMBINED_TOTAL.match(row.label) and not _COMBINED_TOTAL.match(block_total.label)
            ):
                block_total = row  # "Total (a+b)" adds up the section totals "Total (a)", "(b)"
        elif in_commitments:
            commitments.append(row)
        else:
            contingent.append(row)
    return contingent, commitments, block_total, grand_total


def _printed_total(
    commitments: Sequence[_Row], block_total: _Row | None, grand_total: _Row | None
) -> _Row | None:
    """A total inside the contingent block; else a grand total when every commitment line is nil."""
    if block_total is not None:
        return block_total
    if grand_total is not None and all(all(_is_nil(v) for v in r.values) for r in commitments):
        return grand_total
    return None


def _calculated(contingent: Sequence[_Row], columns: int) -> tuple[list[Decimal], str] | None:
    numeric = [r for r in contingent if not all(_is_nil(v) for v in r.values)]
    if not numeric or any(not any(p.search(r.label) for p in _SUBHEADS) for r in numeric):
        return None  # an unrecognised row: never guess
    sums = [
        sum(
            (_decimal(r.values[i]) for r in numeric if not _is_nil(r.values[i])),
            Decimal(0),
        )
        for i in range(columns)
    ]
    return sums, " + ".join(r.text for r in numeric)


def _fact(period: str, value: str, page: int, evidence: str, unit: str, basis: str) -> Fact:
    return Fact(
        f"{KEY}[{period}]",
        value,
        page,
        evidence,
        FOUND,
        unit=unit,
        period=period,
        basis=basis,
    )


# "Amount | As a % of Net Worth (%)" under each period: the header may wrap a word over lines.
_PAIRED_HEADER = re.compile(r"as\s+a\s*%\s*of\s*" + r"\s*".join("networth"), re.I)
_PAIRED_LOOKAHEAD = 30
_CONTINUED_WITHIN = 4  # a header this near the page top continues the previous page's table
_HEADER_START = re.compile(r"\s*(?:(?:s|sr|sl)\.?\s*no\.?\s*)?particulars?\b", re.I)
_HEADER_WORDS = re.compile(
    r"\b(?:particulars?|as|at|on|of|for|the|year|years|period|ended|stub|months?|three|six|nine|"
    r"fiscal|fy|and|restated|consolidated|standalone|financial|statements?|rs|inr|in|lakhs?|"
    r"millions?|crores?|amounts?|no|sl|sr|s|notes?|except|percentages?|proforma|pro|forma|"
    r"special|purpose|carved|out|combined|basis|\u20b9|" + _MONTH_NAMES + r")\b",
    re.I,
)


def _header_end(lines: Sequence[str], start: int) -> int:
    """First line after the header block: one that holds more than header words and dates."""
    for j in range(start, min(len(lines), start + _HEADER_LINES)):
        rest = _ABBREV_DATE.sub(" ", _NAMED_DATE.sub(" ", _NUMERIC_DATE.sub(" ", lines[j])))
        rest = _HEADER_WORDS.sub(" ", rest)
        if re.search(r"[A-Za-z]{2,}|\([a-z]\)", rest) or (
            j > start and re.match(r"\s*[IVX]+\.", lines[j])
        ):
            return j
    return min(len(lines), start + _HEADER_LINES)


def _table_facts(
    lines: Sequence[str], start: int, page: int, scope: str, context_unit: str
) -> list[Fact]:
    end = _header_end(lines, start)
    header = "\n".join(lines[start:end])
    dates = _dates(header)
    if not dates:
        return []
    body = lines[end : end + _TABLE_LINES]
    paired = bool(_PAIRED_HEADER.search(one_line(" ".join([header, *body[:_PAIRED_LOOKAHEAD]]))))
    rows = _rows(body, len(dates), paired)
    if rows is None:
        return []
    contingent, commitments, block_total, grand_total = _split(rows)
    unit = _unit(header) or context_unit
    basis = f"closing; {scope}"
    total = _printed_total(commitments, block_total, grand_total)
    if total is not None:
        return [
            _fact(d, str(_decimal(v)), page, total.text, unit, basis)
            for d, v in zip(dates, total.values, strict=True)
            if not _is_nil(v)
        ]
    calc = _calculated(contingent, len(dates))
    if calc is None:
        return []
    sums, evidence = calc
    return [
        _fact(
            d, f"{s:.2f}", page, f"{CALCULATED}: {evidence}", unit,
            f"{CALCULATED}; sum of printed components; {basis}",
        )
        for d, s in zip(dates, sums, strict=True)
    ]  # fmt: skip


def _continues(pages: Sequence[str], idx: int, header_line: int) -> bool:
    """The header sits at the top of the page and the previous page holds a contingent
    liabilities table (its lead-in and its own "Particulars" header): the table runs on.
    """
    if idx == 0 or header_line > _CONTINUED_WITHIN:
        return False
    if header_line == 0:
        top = pages[idx].splitlines()[: _CONTINUED_WITHIN + 1]
        if not any(_HEADER_START.match(line) for line in top):
            return False
    previous = pages[idx - 1]
    lead = re.search(r"contingent\s+liabilit", previous, re.I)
    if lead is None:
        return False
    return any(_HEADER_START.match(line) for line in previous[lead.start() :].splitlines())


def extract_contingent_liabilities(
    pages: Sequence[str], explicit_scope: Callable[[str], str | None]
) -> list[Fact]:
    """The contingent liabilities of the first table on each period that prints one."""
    found: list[Fact] = []
    seen: set[str] = set()
    for idx, text in enumerate(pages):
        if not re.search(r"contingent\s+liabilit", text, re.I) and not _continues(pages, idx, 0):
            continue
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if not _HEADER_START.match(line):
                continue
            before = "\n".join(lines[max(0, i - 18) : i])
            if not re.search(r"contingent\s+liabilit", before, re.I) and not _continues(
                pages, idx, i
            ):
                continue  # the table's own lead-in must name contingent liabilities
            window = "\n".join(lines[max(0, i - 18) : i + _TABLE_LINES])
            scope = explicit_scope(window) or SCOPE_NOT_STATED
            for fact in _table_facts(lines, i, idx, scope, _unit(before)):
                if fact.key not in seen:
                    seen.add(fact.key)
                    found.append(fact)
    return found
