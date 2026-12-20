"""Code verification of AI-proposed values (ADR-0055). AI proposes; this module decides nothing
except whether the proposal is literally printed where the AI says it is.

A proposal passes only when all hold on the cited page, which must be one of the pages sent:
1. the label as printed is on the page and is an allowed label for the field;
2. the exact number is on the label's line (or the next line when the label line holds no number);
3. for a period field, the number sits in the column whose header date is the claimed period end;
4. the unit is one the field may carry and, for an amount, the page prints that unit.
Anything else is a rejection with a reason code. Values are Decimal; nothing is calculated.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.reading.numbers import parse_number
from app.reading.periods import dates_in_order, split_header_dates

MONEY_UNITS = frozenset({"INR_MILLION", "INR_LAKH", "INR_CRORE", "INR_THOUSAND"})
UNIT_SCALE = {"INR_THOUSAND": 3, "INR_LAKH": 5, "INR_MILLION": 6, "INR_CRORE": 7, "INR": 0}
_UNIT_WORDS = {
    "INR_MILLION": re.compile(r"million|\bmn\b", re.I),
    "INR_LAKH": re.compile(r"lakh|\blacs?\b", re.I),
    "INR_CRORE": re.compile(r"crore|\bcr\b", re.I),
    "INR_THOUSAND": re.compile(r"thousand|['’]000", re.I),
}
MAX_HEADER_LINES = 40
MAX_EPS = Decimal("100000")
_TOKEN = re.compile(r"\(?-?[\d,]*\d(?:\.\d+)?\)?%?")
_FISCAL = re.compile(r"\b(?:fiscal|FY)\s*(?:year\s*)?(\d{4})(?:\s*[-–/]\s*(\d{2,4}))?", re.I)


@dataclass(frozen=True)
class FieldSpec:
    key: str
    meaning: str
    page_hint: re.Pattern[str]
    label_ok: re.Pattern[str]
    label_bad: re.Pattern[str] | None
    units: frozenset[str]
    static: bool = False
    page_must: re.Pattern[str] | None = None


def _rx(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.I)


FIELD_SPECS: dict[str, FieldSpec] = {
    s.key: s
    for s in (
        FieldSpec(
            "fin.revenue_from_operations",
            "Revenue from operations for each reporting period",
            _rx(r"revenue\s+from\s+operations?|income\s+from\s+operations"),
            _rx(r"revenue\s+from\s+operations?|income\s+from\s+operations"),
            _rx(r"other\s+income|growth|%|margin"),
            MONEY_UNITS,
        ),
        FieldSpec(
            "fin.pat",
            "Restated profit after tax (profit for the year or period) for each reporting period",
            _rx(r"profit\s*(?:/\s*\(?loss\)?\s*)?(?:after\s+tax|for\s+the)|\bPAT\b|net\s+profit"),
            _rx(r"profit\s*(?:/\s*\(?loss\)?\s*)?(?:after\s+tax|for\s+the)|\bPAT\b|net\s+profit"),
            _rx(
                r"before\s+tax|non[-\s]?controlling|comprehensive|margin|%|growth|"
                r"discontinued|exceptional"
            ),
            MONEY_UNITS,
        ),
        FieldSpec(
            "fin.eps_diluted",
            "Diluted earnings per equity share for each reporting period",
            _rx(r"diluted"),
            _rx(r"diluted"),
            _rx(r"weighted|number\s+of"),
            frozenset({"INR"}),
        ),
        FieldSpec(
            "fin.cfo",
            "Net cash from (used in) operating activities for each reporting period",
            _rx(r"operating\s+activities"),
            _rx(r"operating\s+activities"),
            _rx(r"before\s+working|investing|financing|changes\s+in"),
            MONEY_UNITS,
        ),
        FieldSpec(
            "fin.net_worth",
            "Net worth (an explicit 'Net Worth' row first; else total equity / shareholders' funds"
            " attributable to owners) for each reporting date",
            _rx(r"net\s*worth|total\s+equity|shareholders['’]?\s+funds"),
            _rx(
                r"net\s*worth|total\s+equity|shareholders['’]?\s+funds|"
                r"equity\s+attributable\s+to\s+(?:the\s+)?(?:owners|equity\s+holders)"
            ),
            _rx(r"liabilities|non[-\s]?controlling|return\s+on|ratio|%|per\s+share"),
            MONEY_UNITS,
        ),
        FieldSpec(
            "fin.contingent_liabilities",
            "Total contingent liabilities (claims not acknowledged as debts, guarantees)"
            " at each date",
            _rx(r"contingent\s+liabilit"),
            _rx(r"total|contingent|claims?|guarantee|demand|duty|tax|disput|acknowledged"),
            _rx(r"%|ratio"),
            MONEY_UNITS,
            page_must=_rx(r"contingent\s+liabilit"),
        ),
        FieldSpec(
            "fin.ebitda_disclosed",
            "EBITDA as disclosed by the issuer for each reporting period",
            _rx(r"\bEBITDA\b"),
            _rx(r"\bEBITDA\b"),
            _rx(r"margin|%|adjusted"),
            MONEY_UNITS,
        ),
        FieldSpec(
            "issue.fresh_shares",
            "Number of equity shares in the fresh issue (cover page)",
            _rx(r"fresh\s+issue"),
            _rx(r"fresh\s+issue"),
            None,
            frozenset({"SHARES"}),
            static=True,
        ),
        FieldSpec(
            "issue.ofs_shares",
            "Total number of equity shares in the offer for sale (cover page)",
            _rx(r"offer\s+for\s+sale"),
            _rx(r"offer\s+for\s+sale"),
            None,
            frozenset({"SHARES"}),
            static=True,
        ),
    )
}


@dataclass(frozen=True)
class Proposal:
    """One row of AI output, as the AI wrote it (strings, 1-based page)."""

    field: str
    period_end: str
    value_as_printed: str
    unit: str
    page: int
    label_as_printed: str


@dataclass(frozen=True)
class Verdict:
    accepted: bool
    reason: str  # "OK" or a rejection code
    value: Decimal | None = None
    period: date | None = None
    page_index0: int = -1
    line: str = ""


def _norm(text: str) -> str:
    return " ".join(text.replace("’", "'").lower().split())


def _numbers(line: str) -> list[Decimal]:
    out: list[Decimal] = []
    for token in _TOKEN.findall(line):
        if token.endswith("%"):
            continue
        parsed = parse_number(token)
        if parsed is not None and parsed.value is not None and not parsed.is_percent:
            out.append(parsed.value)
    return out


def _fiscal_dates(text: str) -> list[date]:
    out: list[date] = []
    for m in _FISCAL.finditer(text):
        year = int(m.group(1))
        if m.group(2):
            tail = m.group(2)
            year = int(tail) if len(tail) == 4 else (year // 100) * 100 + int(tail)
        found = date(year, 3, 31)
        if found not in out:
            out.append(found)
    return out


def column_dates(lines: Sequence[str], label_at: int, columns: int) -> list[date]:
    """Header dates of the nearest header block above a row, most columns first (<= columns)."""
    best: list[date] = []
    for size in range(1, MAX_HEADER_LINES + 1):
        start = label_at - size
        if start < 0:
            break
        window = "\n".join(lines[start:label_at])
        split = split_header_dates(window)
        plain = dates_in_order(window)
        dates = split if len(split) > len(plain) else (plain or _fiscal_dates(window))
        if len(dates) > columns:
            break
        if len(dates) > len(best):
            best = dates
        if len(best) == columns:
            break
    return best


def _label_lines(lines: Sequence[str], label: str) -> list[int]:
    want = _norm(label)
    hits = []
    for i, line in enumerate(lines):
        joined = _norm(line + (" " + lines[i + 1] if i + 1 < len(lines) else ""))
        if want in _norm(line) or (want in joined and want not in _norm(lines[i + 1])):
            hits.append(i)
    return hits


def _unit_ok(spec: FieldSpec, proposal: Proposal, page: str, value: Decimal) -> bool:
    if proposal.unit not in spec.units:
        return False
    if proposal.unit in _UNIT_WORDS:
        return bool(_UNIT_WORDS[proposal.unit].search(page))
    if proposal.unit == "INR":
        return abs(value) < MAX_EPS
    return value > 0 and value == value.to_integral_value()  # SHARES


def _row_check(
    spec: FieldSpec, lines: Sequence[str], label_at: int, value: Decimal, period: date | None
) -> tuple[str, str]:
    """(reason, line) for the row starting at label_at."""
    row = label_at
    if not _numbers(lines[row]) and row + 1 < len(lines):
        row += 1  # wrapped label: the figures are on the next line
    numbers = _numbers(lines[row])
    if value not in numbers:
        return "NUMBER_NOT_ON_PAGE", ""
    if spec.static:
        return "OK", lines[row]
    dates = column_dates(lines, label_at, len(numbers))
    if not dates:
        return "PERIOD_NOT_CONFIRMED", lines[row]
    mapping = dict(zip(dates, numbers[-len(dates) :], strict=True))
    if period is None or mapping.get(period) != value:
        return "PERIOD_COLUMN_MISMATCH", lines[row]
    return "OK", lines[row]


def verify_proposal(proposal: Proposal, texts: Sequence[str], sent_pages: Sequence[int]) -> Verdict:
    """Accept a proposal only if code finds it printed as claimed (see module docstring)."""
    spec = FIELD_SPECS.get(proposal.field)
    if spec is None:
        return Verdict(False, "FIELD_NOT_ASKED")
    index0 = proposal.page - 1
    if index0 not in sent_pages or not 0 <= index0 < len(texts):
        return Verdict(False, "PAGE_NOT_SENT")
    parsed = parse_number(proposal.value_as_printed)
    if parsed is None or parsed.value is None:
        return Verdict(False, "NOT_A_NUMBER")
    value = parsed.value
    period: date | None = None
    if not spec.static:
        try:
            period = date.fromisoformat(proposal.period_end)
        except ValueError:
            return Verdict(False, "BAD_PERIOD")
    label = proposal.label_as_printed
    if not spec.label_ok.search(label) or (spec.label_bad and spec.label_bad.search(label)):
        return Verdict(False, "LABEL_NOT_ALLOWED")
    page = texts[index0]
    if spec.page_must is not None and not spec.page_must.search(page):
        return Verdict(False, "LABEL_NOT_ALLOWED")
    lines = page.split("\n")
    label_hits = _label_lines(lines, label)
    if not label_hits:
        return Verdict(False, "LABEL_NOT_ON_PAGE")
    reasons = [_row_check(spec, lines, at, value, period) for at in label_hits]
    good = next((line for reason, line in reasons if reason == "OK"), None)
    if good is None:
        order = ("PERIOD_COLUMN_MISMATCH", "PERIOD_NOT_CONFIRMED", "NUMBER_NOT_ON_PAGE")
        found = {reason for reason, _ in reasons}
        return Verdict(False, next(r for r in order if r in found))
    if not _unit_ok(spec, proposal, page, value):
        return Verdict(False, "UNIT_NOT_SANE")
    return Verdict(True, "OK", value, period, index0, good.strip()[:120])


def rank_pages(
    field: str, texts: Sequence[str], known_pages: Sequence[int] = (), limit: int = 5
) -> list[int]:
    """0-based pages most likely to print the field: label hits on lines with figures, plus pages
    where the rules already read the same field (another period). At most `limit` pages."""
    spec = FIELD_SPECS[field]
    scores: dict[int, int] = {}
    for index, text in enumerate(texts):
        if spec.page_must is not None and not spec.page_must.search(text):
            continue
        hits = sum(1 for line in text.split("\n") if spec.page_hint.search(line) and _numbers(line))
        if hits:
            scores[index] = hits + (3 if index in known_pages else 0)
            if spec.static and index < 20:
                scores[index] += 2  # cover and the offer summary sit at the front
    ranked = sorted(scores, key=lambda i: (-scores[i], i))
    return ranked[:limit]
