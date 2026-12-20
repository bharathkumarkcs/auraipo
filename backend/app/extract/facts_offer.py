"""Offer-summary, allocation-share, post-offer capital, and basis-explicit net worth rules (A28)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from app.extract.facts_common import (
    BLANK,
    FOUND,
    NOT_DISCLOSED,
    Fact,
    fact_unit,
    one_line,
)
from app.extract.facts_contingent import extract_contingent_liabilities
from app.extract.facts_cover import revised_fresh_facts
from app.extract.facts_ratios import MONTHS

OFFER_KEYS = (
    "issue.fresh_issue_amount",
    "issue.fresh_shares",
    "issue.total_size_gross",
    "issue.qib_pct",
    "issue.nii_pct",
    "issue.retail_pct",
    "issue.qib_shares",
    "issue.nii_shares",
    "issue.retail_shares",
    "issue.anchor_portion_shares",
    "cap.promoter_post_pct",
    "cap.public_post_pct",
    "cap.public_post_shares",
    "fin.net_worth",
    "fin.contingent_liabilities",
    "fin.ebitda_disclosed",
)

SCOPE_NOT_STATED = "scope not stated"  # printed text names no scope; a person confirms
_AMT = r"(\[●\]|[\d,]+(?:\.\d+)?)"
_SHARES = r"(\[●\]|[\d,]+)"
_MONTH = "|".join(m.capitalize() for m in MONTHS)
_DATE = re.compile(rf"(?P<m>{_MONTH})\s+(?P<d>\d{{1,2}}),?\s+(?P<y>\d{{4}})")
# a decimal, or comma-grouped whole millions; a bare year or day is never an amount
_NUMBER = r"\(?-?(?:\d[\d,]*\.\d+|\d{1,3}(?:,\d{2,3})+)\)?"

_FRESH_LINE = re.compile(
    rf"Fresh Issue\s*(?:\(\d+\))?\s*Up\s*to\s*{_SHARES}\s*Equity Shares"
    rf"(?:\s*(?:of|bearing)\s+face value(?:\s+of)?\s+₹\s*\d+(?:\.\d+)?\s+each)?,?"
    rf"\s*aggregating\s*(?:to|up to)\s*₹\s*{_AMT}\s*million",
    re.I | re.S,
)
# Shares only: an SME cover prints the amount in lakh or as [●]. Front pages only (the cover table).
_FRESH_SHARES_ONLY = re.compile(
    r"Fresh\s+Issue\s*(?:\(\d+\))?\s*(?:of\s+)?Up\s*to\s+(\d{1,3}(?:,\d{2,3})+)\s+Equity\s+Shares",
    re.I,
)
FRONT_PAGES = 5
_TOTAL_OFFER = re.compile(
    rf"(?<!for Sale\s)\bOffer\s*(?:\(\d+\)\s*)*(?:of\s+)?(?:up\s+to\s+)?"
    rf"(?:\[●\]|[\d,]+)\s*Equity Shares\s+(?:of|bearing)\s+face value(?:\s+of)?\s+"
    rf"₹\s*\d+(?:\.\d+)?\s+each,?\s*aggregating\s*(?:to|up to)\s*₹\s*{_AMT}\s*million",
    re.I | re.S,
)
_PURE_OFS = re.compile(r"The\s+Offer\s+comprises:\s*Offer\s+for\s+Sale", re.I)
_NO_PROCEEDS = re.compile(
    r"will\s+not\s+receive\s+any\s+(?:portion\s+of\s+the\s+)?proceeds\s+from\s+the\s+Offer",
    re.I,
)

_ALLOC_PCTS = (
    (
        "issue.qib_pct",
        re.compile(
            r"(?:Not more than|at least|Allocation to QIBs[^\d]{0,30})\s*"
            r"(\d+)%\s*of\s+the\s+Net\s+Offer[^\n.]{0,80}?(?:QIB|Qualified Institutional)",
            re.I | re.S,
        ),
    ),
    (
        "issue.nii_pct",
        re.compile(
            r"Not less than\s*(\d+)%\s*of\s+the\s+Net\s+Offer[^\n.]{0,80}?Non-Institutional",
            re.I | re.S,
        ),
    ),
    (
        "issue.retail_pct",
        re.compile(
            r"(?:Not less than|Not more than)\s*(\d+)%\s*of\s+the\s+Net\s+Offer[^\n.]{0,80}?Retail",
            re.I | re.S,
        ),
    ),
)
_ALLOC_SHARES = (
    (
        "issue.qib_shares",
        re.compile(
            rf"QIB Portion[^\n]{{0,40}}?(?:Not more than|Not less than|Up to)\s+"
            rf"{_SHARES}\s+Equity Shares",
            re.I,
        ),
    ),
    (
        "issue.anchor_portion_shares",
        re.compile(
            rf"Anchor Investor Portion[^\n]{{0,40}}?Up to\s+{_SHARES}\s+Equity Shares",
            re.I,
        ),
    ),
    (
        "issue.nii_shares",
        re.compile(
            rf"Non-Institutional Portion[^\n]{{0,40}}?"
            rf"(?:Not less than|Not more than|Up to)\s+{_SHARES}\s+Equity Shares",
            re.I,
        ),
    ),
    (
        "issue.retail_shares",
        re.compile(
            rf"Retail Portion[^\n]{{0,40}}?"
            rf"(?:Not less than|Not more than|Up to)\s+{_SHARES}\s+Equity Shares",
            re.I,
        ),
    ),
)

_POST_CAP_PROMOTER = re.compile(
    rf"Promoters?(?:\s+and\s+Promoter\s+Group)?\s*\(A\)\s+[\d.]+%?\s+{_SHARES}\s+(\[●\]|\d+(?:\.\d+)?)%?",
    re.I,
)
_POST_CAP_PUBLIC = re.compile(
    rf"Public\s*\(B\)\s+[\d.]+%?\s+{_SHARES}\s+(\[●\]|\d+(?:\.\d+)?)%?",
    re.I,
)

_SCOPES = (
    ("Restated Consolidated", re.compile(r"Restated Consolidated", re.I)),
    ("Restated Standalone", re.compile(r"Restated Standalone", re.I)),
    ("Consolidated", re.compile(r"\bConsolidated\b", re.I)),
    ("Standalone", re.compile(r"\bStandalone\b", re.I)),
)


def _money_str(raw: str) -> str:
    return str(Decimal(raw.replace(",", "")))


def _digits_str(raw: str) -> str:
    return raw.replace(",", "")


def _token_fact(
    key: str,
    raw: str,
    page: int,
    evidence: str,
    *,
    is_money: bool = False,
) -> Fact:
    blank = raw.strip() == BLANK
    status = NOT_DISCLOSED if blank else FOUND
    value = None if blank else (_money_str(raw) if is_money else _digits_str(raw))
    return Fact(
        key,
        value,
        page,
        one_line(evidence)[:160],
        status,
        unit=fact_unit(key, status),
    )


def _extract_offer_sizes(pages: Sequence[str]) -> list[Fact]:
    found: list[Fact] = revised_fresh_facts(pages)  # a revised size replaces the original
    seen: set[str] = {f.key for f in found}
    for idx, text in enumerate(pages[:FRONT_PAGES]):
        only = _FRESH_SHARES_ONLY.search(text)
        if only and not _FRESH_LINE.search(text) and "issue.fresh_shares" not in seen:
            found.append(_token_fact("issue.fresh_shares", only.group(1), idx, only.group(0)))
            seen.add("issue.fresh_shares")
    for idx, text in enumerate(pages):
        fresh = _FRESH_LINE.search(text)
        if fresh:
            if "issue.fresh_shares" not in seen:
                found.append(_token_fact("issue.fresh_shares", fresh.group(1), idx, fresh.group(0)))
                seen.add("issue.fresh_shares")
            if "issue.fresh_issue_amount" not in seen:
                found.append(
                    _token_fact(
                        "issue.fresh_issue_amount",
                        fresh.group(2),
                        idx,
                        fresh.group(0),
                        is_money=True,
                    )
                )
                seen.add("issue.fresh_issue_amount")
        total = _TOTAL_OFFER.search(text)
        if total and "issue.total_size_gross" not in seen:
            found.append(
                _token_fact(
                    "issue.total_size_gross",
                    total.group(1),
                    idx,
                    total.group(0),
                    is_money=True,
                )
            )
            seen.add("issue.total_size_gross")
    if "issue.fresh_issue_amount" not in seen:
        for idx, text in enumerate(pages):
            pure, no_proceeds = _PURE_OFS.search(text), _NO_PROCEEDS.search(text)
            if pure and no_proceeds:
                quote = " ".join(f"{pure.group(0)} ... {no_proceeds.group(0)}".split())
                found.append(
                    Fact(
                        "issue.fresh_issue_amount",
                        "0",
                        idx,
                        quote,
                        FOUND,
                        unit="INR million",
                    )
                )
                found.append(
                    Fact(
                        "issue.fresh_shares",
                        "0",
                        idx,
                        quote,
                        FOUND,
                        unit="shares",
                    )
                )
                break
    return found


def _extract_allocations(pages: Sequence[str]) -> list[Fact]:
    found: list[Fact] = []
    seen: set[str] = set()
    for idx, text in enumerate(pages):
        for key, pattern in _ALLOC_PCTS:
            if key in seen:
                continue
            m = pattern.search(text)
            if m:
                found.append(
                    Fact(
                        key,
                        m.group(1),
                        idx,
                        one_line(m.group(0))[:160],
                        FOUND,
                        unit="percent",
                    )
                )
                seen.add(key)
        for key, pattern in _ALLOC_SHARES:
            if key in seen:
                continue
            m = pattern.search(text)
            if m:
                found.append(_token_fact(key, m.group(1), idx, m.group(0)))
                seen.add(key)
    return found


def _extract_post_offer_capital(pages: Sequence[str]) -> list[Fact]:
    found: list[Fact] = []
    seen: set[str] = set()
    for idx, text in enumerate(pages):
        if "post-offer" not in text.lower() and "capital structure" not in text.lower():
            continue
        prom = _POST_CAP_PROMOTER.search(text)
        if prom and "cap.promoter_post_pct" not in seen:
            found.append(_token_fact("cap.promoter_post_pct", prom.group(2), idx, prom.group(0)))
            seen.add("cap.promoter_post_pct")
        pub = _POST_CAP_PUBLIC.search(text)
        if pub:
            if "cap.public_post_shares" not in seen:
                found.append(_token_fact("cap.public_post_shares", pub.group(1), idx, pub.group(0)))
                seen.add("cap.public_post_shares")
            if "cap.public_post_pct" not in seen:
                found.append(_token_fact("cap.public_post_pct", pub.group(2), idx, pub.group(0)))
                seen.add("cap.public_post_pct")
    return found


def _explicit_scope(context: str) -> str | None:
    has_cons = bool(re.search(r"\bconsolidated\b", context, re.I))
    has_stand = bool(re.search(r"\bstandalone\b", context, re.I))
    if has_cons == has_stand:
        return None
    for label, pattern in _SCOPES:
        if pattern.search(context):
            return label
    return None


def _iso_date(match: re.Match[str]) -> str:
    return date(
        int(match.group("y")), MONTHS[match.group("m").lower()], int(match.group("d"))
    ).isoformat()


def _signed_decimal(token: str) -> str:
    neg = token.startswith("(") or token.startswith("-")
    val = Decimal(token.strip("()-").replace(",", ""))
    return str(-val if neg else val)


def _extract_net_worth(pages: Sequence[str]) -> list[Fact]:
    """Extract fin.net_worth only when BOTH basis (closing/average) and scope are explicit."""
    found: list[Fact] = []
    seen_keys: set[tuple[str, str]] = set()
    nw_line = re.compile(
        rf"^(?P<label>.*?\bNet\s+Worth\b.*?)\s+(?P<vals>(?:{_NUMBER}\s+)*{_NUMBER})\s*$",
        re.I,
    )
    for idx, text in enumerate(pages):
        if "net worth" not in text.lower():
            continue
        lines = text.splitlines()
        for row_i, raw_line in enumerate(lines):
            stripped = raw_line.strip()
            if "return on net worth" in stripped.lower():
                continue
            m = nw_line.match(stripped)
            if not m:
                continue
            label = m.group("label")
            vals = m.group("vals").split()
            context = "\n".join(lines[max(0, row_i - 18) : row_i + 1])
            # Take only the portion of the page near/after the closest heading if present
            if "derived from" in context.lower():
                context = context[context.lower().rfind("derived from") :]
            scope = _explicit_scope(context)
            if scope is None:
                continue  # refuse to pick consolidated vs standalone silently
            if re.search(r"\baverage\b", label, re.I) and len(vals) == 1:
                basis = f"average; {scope}"
                key = "fin.net_worth[average]"
                if (key, basis) not in seen_keys:
                    seen_keys.add((key, basis))
                    found.append(
                        Fact(
                            key,
                            _signed_decimal(vals[0]),
                            idx,
                            stripped[:160],
                            FOUND,
                            unit="INR million",
                            period="average",
                            basis=basis,
                        )
                    )
                continue
            header_slice = "\n".join(lines[max(0, row_i - 12) : row_i])
            cut = header_slice.lower().rfind("particulars")
            if cut >= 0:  # only the table's own heading carries the column dates
                header_slice = header_slice[cut:]
            if not re.search(r"\bas (?:at|on)\b|year ended", header_slice, re.I):
                continue
            dates = [_iso_date(dm) for dm in _DATE.finditer(header_slice)]
            if len(dates) != len(vals):
                continue
            basis = f"closing; {scope}"
            for period_end, val in zip(dates, vals, strict=True):
                key = f"fin.net_worth[{period_end}]"
                if (key, basis) not in seen_keys:
                    seen_keys.add((key, basis))
                    found.append(
                        Fact(
                            key,
                            _signed_decimal(val),
                            idx,
                            stripped[:160],
                            FOUND,
                            unit="INR million",
                            period=period_end,
                            basis=basis,
                        )
                    )
    return found


_ANY_AMOUNT = r"\(?-?\d[\d,]*(?:\.\d+)?\)?"  # safe here: the count must equal the dated columns
_EBITDA_ROW = re.compile(
    rf"^EBITDA(?:\s*\(\d+\))?\s*(?:\(?\s*₹\s*(?:in\s+)?millions?\s*\)?)?\s+"
    rf"(?P<vals>(?:{_ANY_AMOUNT}\s+)*{_ANY_AMOUNT})\s*$",
    re.I,
)
_QUARTER_COL = re.compile(r"(?:three|six|nine)\s+months\s+ended", re.I)
_BARE_YEAR = re.compile(r"\b(20\d\d)\b")


def _column_layout(header: str) -> tuple[int, list[str]] | None:
    """(number of stub columns, year-end dates of the full-year columns, oldest last).

    A stub phrase ("three months ended") is one column whether or not its date is printed beside
    it: when the stub date and the year dates interleave, the stub's year also sits among the
    years. The full-year dates are therefore taken from the right-hand end of the printed years.
    """
    flat = " ".join(header.split())
    stubs = len(_QUARTER_COL.findall(flat))
    year = re.search(r"year\s+ended\s+", flat, re.I)
    first = _DATE.match(flat, year.end()) if year else None
    if first is None:
        return None
    iso = _iso_date(first)
    years = [iso[:4], *(m.group(1) for m in _BARE_YEAR.finditer(flat, first.end()))]
    return stubs, [f"{y}{iso[4:]}" for y in years]


def _extract_disclosed_ebitda(pages: Sequence[str]) -> list[Fact]:
    """Read the printed EBITDA row of a key-metrics table, one fact per full-year column."""
    found: list[Fact] = []
    seen: set[str] = set()
    for idx, text in enumerate(pages):
        lines = text.splitlines()
        for row_i, raw_line in enumerate(lines):
            match = _EBITDA_ROW.match(raw_line.strip())
            if not match:
                continue
            context = "\n".join(lines[max(0, row_i - 10) : row_i])
            cut = context.lower().rfind("particulars")
            header = context[cut:] if cut >= 0 else ""
            layout = _column_layout(header)
            vals = match.group("vals").split()
            if layout is None or len(vals) <= layout[0]:
                continue
            stubs, year_dates = layout
            wanted = len(vals) - stubs
            if len(year_dates) < wanted:
                continue
            columns = [("", False)] * stubs + [(d, True) for d in year_dates[-wanted:]]
            scope = _explicit_scope(context) or SCOPE_NOT_STATED
            for (period_end, is_year), val in zip(columns, vals, strict=True):
                key = f"fin.ebitda_disclosed[{period_end}]"
                if not is_year or key in seen:
                    continue
                seen.add(key)
                found.append(
                    Fact(
                        key,
                        _signed_decimal(val),
                        idx,
                        " ".join(raw_line.split()),
                        FOUND,
                        unit="INR million",
                        period=period_end,
                        basis=f"disclosed non-GAAP; {scope}",
                    )
                )
    return found


def extract_offer_facts(pages: Sequence[str]) -> list[Fact]:
    return [
        *_extract_offer_sizes(pages),
        *_extract_allocations(pages),
        *_extract_post_offer_capital(pages),
        *_extract_net_worth(pages),
        *extract_contingent_liabilities(pages, _explicit_scope),
        *_extract_disclosed_ebitda(pages),
    ]
