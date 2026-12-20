# ruff: noqa: E501  (long regex and sample-text lines are kept whole for readability)
"""Anchor allocation letter in the standard published layout (rows, totals, category sentences).

The letter to the exchanges lists each anchor investor on a numbered row: shares allocated, share
of the anchor portion, price and amount. Long names wrap above and below the row line. The main
table ends at its TOTAL row; scheme-wise tables that follow are not counted again. Sentences after
the table state the shares that went to domestic mutual funds and to life insurers.

Everything is Decimal. Concentration figures are worked out from the rows only when the rows add
up to the stated total (footing); otherwise they are left out and the footing problem is reported.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.extract.companion_documents import CompanionCandidate, _iso_date, _make_found
from app.vault.registry import DocType

HUNDRED = Decimal(100)
_ROW = re.compile(
    r"^(?P<no>\d{1,3})\.\s*(?P<name>.*?)\s*(?P<shares>\d[\d,]*)\s+(?P<pct>\d{1,3}(?:\.\d{1,4})?)%\s+"
    r"(?P<price>\d[\d,]*\.\d{2})\s+(?P<amount>\d[\d,]*\.\d{2})\s*$"
)
_TOTAL = re.compile(
    r"^TOTAL\s+(?P<shares>\d[\d,]*)\s+(?P<pct>\d{1,3}(?:\.\d{1,4})?)%\s+(?P<amount>\d[\d,]*\.\d{2})\s*$",
    re.I,
)
_CUR = r"(?:Rs\.?|₹|INR|`)?"
_ALLOCATION = re.compile(
    r"allocation\s+of\s+(?P<shares>\d[\d,]*)\s+Equity\s+Shares\s+in\s+aggregate,?\s+to\s+Anchor\s+"
    r"Investors\s+at\s+the\s+Anchor\s+Investor\s+Allocation\s+Price\s+of\s+"
    + _CUR
    + r"\s*(?P<price>\d[\d,]*(?:\.\d+)?)",
    re.I,
)
_MEETING = re.compile(r"meeting\s+held\s+on\s+(?P<date>[A-Za-z]+\s+\d{1,2},?\s+\d{4})", re.I)
_SHARE_OF_TOTAL = (
    r"(?P<shares>\d[\d,]*)\s+Equity\s+Shares\s+\(i\.e\.\s*(?P<pct>\d{1,3}(?:\.\d+)?)%\s+of\s+the\s+"
    r"total\s+allocation\s+to\s+Anchor\s+Investors\)\s+were\s+allocated\s+to\s+(?P<count>\d+)\s+"
)
_MUTUAL_FUNDS = re.compile(
    _SHARE_OF_TOTAL
    + r"domestic\s+Mutual\s+Funds?\s+applied\s+through\s+a\s+total\s+of\s+(?P<schemes>\d+)\s+schemes",
    re.I,
)
_INSURERS = re.compile(
    _SHARE_OF_TOTAL
    + r"Life\s+Insurance\s+Compan(?:y|ies)\s+\(through\s+(?P<schemes>\d+)\s+schemes?\)",
    re.I,
)


@dataclass(frozen=True)
class AnchorRow:
    number: int
    name: str
    shares: Decimal
    pct: Decimal
    price: Decimal
    amount: Decimal
    page_index: int
    quote: str


@dataclass(frozen=True)
class CategoryShare:
    """Shares that went to one investor category, as the letter states them."""

    shares: Decimal
    pct: Decimal
    investors: int
    schemes: int
    page_index: int
    quote: str


@dataclass(frozen=True)
class AnchorLetter:
    rows: tuple[AnchorRow, ...]
    total_shares: Decimal | None
    total_amount: Decimal | None
    total_page_index: int | None
    price: Decimal | None
    allocation_date: str | None
    allocation_page_index: int | None
    mutual_funds: CategoryShare | None
    insurers: CategoryShare | None
    footing_ok: bool

    def top_pct(self, k: int) -> Decimal | None:
        """Share of the anchor portion taken by the k largest allocations (rows must foot)."""
        if not self.footing_ok or not self.rows or not self.total_shares:
            return None
        largest = sorted((row.shares for row in self.rows), reverse=True)[:k]
        return sum(largest, Decimal(0)) / self.total_shares * HUNDRED


def _number(raw: str) -> Decimal | None:
    try:
        value = Decimal(raw.replace(",", ""))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _is_name_line(line: str) -> bool:
    """A wrapped name part: no lowercase letters (names are printed in capitals in this layout)."""
    stripped = line.strip()
    return bool(stripped) and not any(ch.islower() for ch in stripped)


def _names(lines: list[str], hits: list[tuple[int, re.Match[str]]]) -> list[str]:
    """Names of the rows on one page: a two-line name sits above and below an empty row line;
    a three-line name has one line above, one on the row line and one below."""
    names: list[str] = []
    after_previous = 0
    for position, (index, match) in enumerate(hits):
        inline = match.group("name").strip()
        gap_start = hits[position - 1][0] + 1 if position else None
        if not inline:
            before = 1
        elif gap_start is None:
            before = 1 if index > 0 and _is_name_line(lines[index - 1]) else 0
        else:
            before = max(0, min(1, index - gap_start - after_previous))
        parts = [
            lines[index - offset].strip() for offset in range(before, 0, -1) if index - offset >= 0
        ]
        parts.append(inline)
        after = before
        parts.extend(
            lines[index + offset].strip()
            for offset in range(1, after + 1)
            if index + offset < len(lines)
        )
        names.append(" ".join(part for part in parts if part))
        after_previous = after
    return names


_FIGURES = (
    r"(?P<shares>\d[\d,]*)\s+(?P<pct>\d{1,3}(?:\.\d{1,4})?)%\s+(?P<price>\d[\d,]*\.\d{2})\s+"
    r"(?P<amount>\d[\d,]*\.\d{2})"
)
_ROW_START = re.compile(r"^\d{1,3}\.(?:\s|$)")


def _clean(text: str) -> str:
    # Some PDFs print the hyphen inside a name as control character 2.
    return text.replace("\x02", "-")


def _stream_mode(lines: list[str]) -> bool:
    """True when a numbered row line carries no figures: the text runs number, name, figures."""
    return any(_ROW_START.match(line.strip()) and not _ROW.match(line.strip()) for line in lines)


def _stream_rows(lines: list[str], page_index: int, first_number: int) -> list[AnchorRow]:
    text = " ".join(line.strip() for line in lines)
    rows: list[AnchorRow] = []
    position, number = 0, first_number
    while True:
        pattern = re.compile(rf"(?<![\d,.])({number})\.\s+(?P<name>.*?)\s*{_FIGURES}")
        match = pattern.search(text, position)
        if match is None:
            return rows
        values = [_number(match.group(key)) for key in ("shares", "pct", "price", "amount")]
        if all(value is not None for value in values):
            shares, pct, price, amount = (value for value in values if value is not None)
            rows.append(
                AnchorRow(
                    number, " ".join(match.group("name").split()), shares, pct, price, amount,
                    page_index, " ".join(match.group(0).split())[:300],
                )
            )  # fmt: skip
        position, number = match.end(), number + 1


def _rows_and_total(
    pages: Sequence[str],
) -> tuple[list[AnchorRow], tuple[Decimal, Decimal, int] | None]:
    rows: list[AnchorRow] = []
    for page_index, raw in enumerate(pages):
        lines = _clean(raw).splitlines()
        end = len(lines)
        total: tuple[Decimal, Decimal, int] | None = None
        for index, line in enumerate(lines):
            found = _TOTAL.match(line.strip())
            if found:
                shares, amount = _number(found.group("shares")), _number(found.group("amount"))
                end = index
                total = (
                    (shares, amount, page_index)
                    if shares is not None and amount is not None
                    else None
                )
                break
        body = lines[:end]
        next_number = rows[-1].number + 1 if rows else 1
        if _stream_mode(body):
            rows.extend(_stream_rows(body, page_index, next_number))
        else:
            hits = [(i, m) for i, line in enumerate(body) if (m := _ROW.match(line.strip()))]
            rows.extend(_page_rows(body, hits, page_index))
        if end < len(lines) and rows:
            return rows, total
    return rows, None


def _page_rows(
    lines: list[str], hits: list[tuple[int, re.Match[str]]], page_index: int
) -> list[AnchorRow]:
    out: list[AnchorRow] = []
    for (index, match), name in zip(hits, _names(lines, hits), strict=True):
        values = [_number(match.group(key)) for key in ("shares", "pct", "price", "amount")]
        if any(value is None for value in values):
            continue
        shares, pct, price, amount = (value for value in values if value is not None)
        out.append(
            AnchorRow(
                int(match.group("no")), name, shares, pct, price, amount, page_index,
                lines[index].strip()[:300],
            )
        )  # fmt: skip
    return out


def _category(pages: Sequence[str], pattern: re.Pattern[str]) -> CategoryShare | None:
    for page_index, text in enumerate(pages):
        match = pattern.search(" ".join(text.split()))
        if not match:
            continue
        shares, pct = _number(match.group("shares")), _number(match.group("pct"))
        if shares is None or pct is None:
            continue
        return CategoryShare(
            shares, pct, int(match.group("count")), int(match.group("schemes")), page_index,
            match.group(0)[:300],
        )  # fmt: skip
    return None


def _allocation(
    pages: Sequence[str],
) -> tuple[Decimal | None, Decimal | None, int | None]:
    for page_index, text in enumerate(pages):
        match = _ALLOCATION.search(" ".join(text.split()))
        if match:
            return (
                _number(match.group("shares")),
                _number(match.group("price")),
                page_index,
            )
    return None, None, None


def _meeting_date(pages: Sequence[str]) -> str | None:
    for text in pages:
        match = _MEETING.search(" ".join(text.split()))
        if match:
            return _iso_date(match.group("date"))
    return None


def _foots(rows: list[AnchorRow], total: tuple[Decimal, Decimal, int] | None) -> bool:
    if not rows or total is None:
        return False
    shares, amount, _ = total
    if sum((row.shares for row in rows), Decimal(0)) != shares:
        return False
    if sum((row.amount for row in rows), Decimal(0)) != amount:
        return False
    return all(row.shares * row.price == row.amount for row in rows)


def read_anchor_letter_layout(pages: Sequence[str]) -> AnchorLetter:
    """Read the anchor rows, total, price, date and category sentences of an allocation letter."""
    rows, total = _rows_and_total(pages)
    stated_shares, price, allocation_page = _allocation(pages)
    if price is None and rows and len({row.price for row in rows}) == 1:
        price = rows[0].price
    return AnchorLetter(
        rows=tuple(rows),
        total_shares=total[0] if total else stated_shares,
        total_amount=total[1] if total else None,
        total_page_index=total[2] if total else None,
        price=price,
        allocation_date=_meeting_date(pages),
        allocation_page_index=allocation_page,
        mutual_funds=_category(pages, _MUTUAL_FUNDS),
        insurers=_category(pages, _INSURERS),
        footing_ok=_foots(rows, total)
        and (stated_shares is None or total is None or stated_shares == total[0]),
    )


def _summary(
    letter: AnchorLetter,
) -> list[tuple[str, str, Decimal | None, int, str, str]]:
    """(key, value, number, page, quote, unit) for each figure the letter states or foots to."""
    out: list[tuple[str, str, Decimal | None, int, str, str]] = []
    total_page = letter.total_page_index
    if letter.total_shares is not None:
        page = total_page if total_page is not None else (letter.allocation_page_index or 0)
        out.append(
            (
                "anchor.total_shares",
                str(letter.total_shares),
                letter.total_shares,
                page,
                "Total shares allocated to anchor investors",
                "shares",
            )
        )
    if letter.total_amount is not None and total_page is not None:
        out.append(
            (
                "anchor.total_amount",
                str(letter.total_amount),
                letter.total_amount,
                total_page,
                "TOTAL row of the anchor allocation table",
                "INR",
            )
        )
    if letter.price is not None:
        out.append(
            (
                "anchor.price",
                str(letter.price),
                letter.price,
                letter.allocation_page_index or 0,
                "Anchor Investor Allocation Price",
                "INR per share",
            )
        )
    if letter.allocation_date is not None:
        out.append(
            (
                "anchor.allotment_date",
                letter.allocation_date,
                None,
                letter.allocation_page_index or 0,
                "Board meeting that finalised the allocation",
                "",
            )
        )
    if letter.footing_ok and total_page is not None:
        count = Decimal(len(letter.rows))
        out.append(
            (
                "anchor.num_investors",
                str(count),
                count,
                total_page,
                f"{len(letter.rows)} rows of the anchor allocation table",
                "count",
            )
        )
        for k in (5, 10):
            share = letter.top_pct(k)
            if share is not None:
                out.append(
                    (
                        f"anchor.top{k}_pct",
                        str(share),
                        share,
                        total_page,
                        f"Top {k} of {len(letter.rows)} anchor rows, calculated from the table",
                        "percent",
                    )
                )
    for prefix, item in (
        ("anchor.mf", letter.mutual_funds),
        ("anchor.insurer", letter.insurers),
    ):
        if item is None:
            continue
        out.append(
            (
                f"{prefix}_pct",
                str(item.pct),
                item.pct,
                item.page_index,
                item.quote,
                "percent",
            )
        )
        if prefix == "anchor.mf":
            out.append(
                (
                    "anchor.mf_count",
                    str(item.investors),
                    Decimal(item.investors),
                    item.page_index,
                    item.quote,
                    "count",
                )
            )
            out.append(
                (
                    "anchor.mf_scheme_count",
                    str(item.schemes),
                    Decimal(item.schemes),
                    item.page_index,
                    item.quote,
                    "count",
                )
            )
    return out  # fmt: skip


def anchor_letter_candidates(
    letter: AnchorLetter, doc_type: DocType, source_rank: int, document_id: str
) -> list[CompanionCandidate]:
    """Candidates for the stated anchor figures; concentration only when the rows foot."""
    return [
        _make_found(
            key=key,
            value=value,
            decimal_value=number,
            page_index=page,
            quote=quote,
            doc_type=doc_type,
            source_rank=source_rank,
            document_id=document_id,
            unit=unit,
        )  # fmt: skip
        for key, value, number, page, quote, unit in _summary(letter)
    ]
