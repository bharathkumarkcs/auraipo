# ruff: noqa: E501  (long regex and sample-text lines are kept whole for readability)
"""Companion documents in their published layouts: a label followed by its value, no colon.

Exchange issue pages and security-parameter sheets print "Price Range Rs. 120 to Rs. 126 per
Equity Share", "Bid Lot 119 Equity Shares", "Issue Period 03-Feb-2031 to 05-Feb-2031". Rating
rationales print "Long Term Rating <agency> <grade>/<outlook> (<action>)". These rules read those
lines generically (no company names). They only add a field the labelled reader did not find.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from datetime import date

from app.extract.companion_documents import (
    _MONTHS,
    CompanionCandidate,
    _iso_date,
    _make_found,
    _to_decimal,
)
from app.vault.registry import DocType

_CUR = r"(?:Rs\.?|₹|INR|Re\.?|`)"
_N = r"(\d[\d,]*(?:\.\d+)?)"
_DMY_SHORT = re.compile(r"(\d{1,2})-([A-Za-z]{3})-(\d{4})")
_LINE_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    (
        "issue.face_value",
        re.compile(rf"^Face\s+Value\s+{_CUR}\s*{_N}\s+per\s+Equity\s+Share", re.I),
        "INR per share",
    ),
    (
        "issue.employee_discount_per_share",
        re.compile(rf"^Discount\s+{_CUR}\s*{_N}\s+per\s+Equity\s+Share", re.I),
        "INR per share",
    ),
    (
        "issue.lot_size",
        re.compile(
            r"^(?:Bid\s+Lot|Lot\s+Size|Minimum\s+Order\s+(?:Size|Quantity))\s+(\d[\d,]*)\s+Equity\s+"
            r"Shares?",
            re.I,
        ),
        "shares",
    ),
)
_PAGE_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("issue.ofs_shares", re.compile(r"Offer\s+for\s+Sale\s+of\s+up\s+to\s+(\d[\d,]*)\s+Equity\s+Shares", re.I)),
    ("issue.fresh_shares", re.compile(r"Fresh\s+Issue\s+of\s+up\s+to\s+(\d[\d,]*)\s+Equity\s+Shares", re.I)),
    (
        "issue.employee_reservation_shares",
        re.compile(r"Employee\s+Reservation\s+Portion\s+of\s+up\s+to\s+(\d[\d,]*)\s+Equity\s+Shares", re.I),
    ),
    ("anchor.total_shares", re.compile(r"Anchor\s+reservation\s+portion\s+of\s+(\d[\d,]*)\s+Equity\s+Shares", re.I)),
)  # fmt: skip
_PRICE_RANGE = re.compile(
    rf"^Price\s+(?:Range|Band)\s+{_CUR}?\s*{_N}\s*(?:to|-|–)\s*{_CUR}?\s*{_N}", re.I
)
_ISSUE_PERIOD = re.compile(
    r"^Issue\s+Period\s+(\d{1,2}-[A-Za-z]{3}-\d{4})\s+to\s+(\d{1,2}-[A-Za-z]{3}-\d{4})",
    re.I,
)
_NAMED = (
    ("issuer.brlm", re.compile(r"^Book\s+Running\s+Lead\s+Managers?\s+(\S.*)$", re.I)),
    ("issuer.registrar", re.compile(r"^Registrar\s+to\s+(?:the\s+)?(?:Issue|Offer)\s+(\S.*)$", re.I)),
)  # fmt: skip
_BRLM_SPLIT_HEAD = re.compile(r"^Book\s+Running\s+Lead$", re.I)
_BRLM_SPLIT_TAIL = re.compile(r"^Managers?$", re.I)

_GRADE = r"(?P<grade>AAA|AA|A|BBB|BB|B|C|D)(?P<sign>[+-]?)"
_OUTLOOK = r"(?P<outlook>Stable|Positive|Negative|Developing)"
_LONG_TERM = re.compile(
    r"Long[\s-]+Term\s+Rating\s+(?P<agency>\[?[A-Za-z][A-Za-z ]*?\]?)\s*" + _GRADE
    + r"\s*(?:[/;,]\s*|\(\s*)" + _OUTLOOK,
    re.I,
)  # fmt: skip
_RATING_DATE = re.compile(r"^(?P<date>[A-Za-z]+\s+\d{1,2},?\s+\d{4})\s*\|")

Found = dict[str, CompanionCandidate]
_MakeFn = Callable[..., CompanionCandidate]


def _short_date(text: str) -> str | None:
    match = _DMY_SHORT.fullmatch(text.strip())
    if not match:
        return None
    month = next((v for k, v in _MONTHS.items() if k.startswith(match.group(2).lower())), None)
    if month is None:
        return None
    try:
        return date(int(match.group(3)), month, int(match.group(1))).isoformat()
    except ValueError:
        return None


def _exchange_lines(lines: list[str], page: int, make: _MakeFn, found: Found) -> None:
    for index, line in enumerate(lines):
        for key, pattern, unit in _LINE_RULES:
            match = pattern.search(line)
            if match and key not in found and (value := _to_decimal(match.group(1))) is not None:
                found[key] = make(key, str(value), value, page, line, unit)
        band = _PRICE_RANGE.search(line)
        if band and "issue.price_band_cap" not in found:
            for key, raw in (
                ("issue.price_band_floor", band.group(1)),
                ("issue.price_band_cap", band.group(2)),
            ):
                if (value := _to_decimal(raw)) is not None:
                    found[key] = make(key, str(value), value, page, line, "INR per share")
        period = _ISSUE_PERIOD.search(line)
        if period and "issue.close_date" not in found:
            for key, raw in (
                ("issue.open_date", period.group(1)),
                ("issue.close_date", period.group(2)),
            ):
                if (iso := _short_date(raw)) is not None:
                    found[key] = make(key, iso, None, page, line, "")
        for key, pattern in _NAMED:
            match = pattern.search(line)
            if match and key not in found:
                found[key] = make(key, match.group(1).strip(" ,;"), None, page, line, "")
        if (
            "issuer.brlm" not in found
            and _BRLM_SPLIT_HEAD.match(line)
            and index + 2 < len(lines)
            and _BRLM_SPLIT_TAIL.match(lines[index + 2])
        ):
            head_value = lines[index + 1].strip(" ,;")
            found["issuer.brlm"] = make(
                "issuer.brlm", head_value, None, page, f"{line} {head_value}", ""
            )
    # fmt: skip


def _exchange_page(text: str, page: int, make: _MakeFn, found: Found) -> None:
    lines = [line.strip() for line in text.splitlines()]
    _exchange_lines(lines, page, make, found)
    joined = " ".join(" ".join(lines).replace('"', " ").split())
    for key, pattern in _PAGE_RULES:
        match = pattern.search(joined)
        if match and key not in found and (value := _to_decimal(match.group(1))) is not None:
            found[key] = make(key, str(value), value, page, match.group(0), "shares")


def _rating_page(text: str, page: int, make: _MakeFn, found: Found) -> None:
    for line in (line.strip() for line in text.splitlines()):
        dated = _RATING_DATE.match(line)
        if dated and "rating.date" not in found and (iso := _iso_date(dated.group("date"))):
            found["rating.date"] = make("rating.date", iso, None, page, line, "")
        match = _LONG_TERM.search(line)
        if match and "rating.grade" not in found:
            agency = match.group("agency").strip(" []")
            grade = match.group("grade").upper() + match.group("sign")
            outlook = match.group("outlook").capitalize()
            for key, value in (
                ("rating.agency", agency),
                ("rating.grade", grade),
                ("rating.outlook", outlook),
            ):
                found[key] = make(key, value, None, page, line, "")
    # fmt: skip


_EXCHANGE_TYPES = frozenset(
    {
        DocType.EXCHANGE_ISSUE_INFO,
        DocType.NSE_ISSUE_INFO,
        DocType.POST_ANCHOR_PARAMETERS,
        DocType.POST_ANCHOR,
        DocType.PRICE_BAND_AD,
    }
)
_RATING_TYPES = frozenset({DocType.RATING_RATIONALE})


def read_layout_facts(
    doc_type: DocType, pages: Sequence[str], *, source_rank: int, document_id: str
) -> Found:
    """Fields printed in the published layout of an exchange page, sheet or rating rationale."""

    def make(
        key: str, value: str, number: object, page: int, quote: str, unit: str
    ) -> CompanionCandidate:
        return _make_found(
            key=key, value=value, decimal_value=number if number is not None else None,  # type: ignore[arg-type]
            page_index=page, quote=quote, doc_type=doc_type, source_rank=source_rank,
            document_id=document_id, unit=unit,
        )  # fmt: skip

    found: Found = {}
    for page, text in enumerate(pages):
        if doc_type in _EXCHANGE_TYPES:
            _exchange_page(text, page, make, found)
        elif doc_type in _RATING_TYPES:
            _rating_page(text, page, make, found)
    return found
