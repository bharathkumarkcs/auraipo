"""Anchor book table reader and footing checks (Task A16, CONTRACTS section 8.3).

Reads multi-page anchor investor allocation tables into the contract list shape without ever
recomputing or altering printed amounts. Failed row or total footing checks produce ConflictItem
records for the candidate store and review queue.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Literal

from app.extract.candidate_store import STATIC, ConflictItem

AnchorCategory = Literal["MF", "INSURANCE", "AIF", "FPI", "BANK", "OTHER"]

_CATEGORY_RULES: tuple[tuple[re.Pattern[str], AnchorCategory], ...] = (
    (re.compile(r"\b(?:MUTUAL\s+FUNDS?|MF)\b", re.I), "MF"),
    (re.compile(r"\b(?:INSURANCE|ASSURANCE)\b", re.I), "INSURANCE"),
    (re.compile(r"\b(?:ALTERNATIVE\s+INVESTMENT\s+FUNDS?|AIF)\b", re.I), "AIF"),
    (re.compile(r"\b(?:FOREIGN\s+PORTFOLIO\s+INVESTORS?|FPI)\b", re.I), "FPI"),
    (re.compile(r"\b(?:BANKS?|BANKING)\b", re.I), "BANK"),
)
_HEADING_CATEGORY_RE = re.compile(r"^(?:PART\s+[IVXLC]+|CATEGORY|SUB[-\s]?TOTAL|SECTION)\b", re.I)
_NOTE_RE = re.compile(r"^\s*(?:notes?\s*[:\-]|note\b|\(\d+\)|\*)", re.I)
_TOTAL_RE = re.compile(r"^\s*(?:grand\s+|sub[-\s]?)?total\b", re.I)


@dataclass(frozen=True)
class AnchorInvestorEntry:
    """One anchor investor row matching CONTRACTS 8.3."""

    name: str
    category: AnchorCategory
    shares: str
    price: str
    amount: str
    scheme_count: str
    page_index: int
    quote: str

    def to_contract_dict(self) -> dict[str, str]:
        return {
            "name": self.name,
            "category": self.category,
            "shares": self.shares,
            "price": self.price,
            "amount": self.amount,
            "scheme_count": self.scheme_count,
        }


@dataclass(frozen=True)
class AnchorTableResult:
    investors: tuple[AnchorInvestorEntry, ...]
    investors_json: str
    total_shares: Decimal | None
    total_amount: Decimal | None
    notes: tuple[str, ...]
    conflicts: tuple[ConflictItem, ...]


def map_investor_category(
    *, explicit_cell: str = "", section_heading: str = "", investor_name: str = ""
) -> AnchorCategory:
    """Map category by explicit cell, table heading, or name suffix; else OTHER (never guess)."""
    for source in (explicit_cell, section_heading, investor_name):
        text = source.strip()
        if not text:
            continue
        for pattern, category in _CATEGORY_RULES:
            if pattern.search(text):
                return category
    return "OTHER"


def _parse_decimal(raw: str) -> Decimal | None:
    cleaned = raw.replace(",", "").replace("₹", "").strip()
    if not cleaned:
        return None
    try:
        val = Decimal(cleaned)
    except InvalidOperation:
        return None
    return val if val.is_finite() else None


def _norm_int_str(raw: str) -> str:
    dec = _parse_decimal(raw)
    if dec is None:
        return ""
    return str(int(dec))


def _norm_dec_str(raw: str) -> str:
    cleaned = raw.replace(",", "").replace("₹", "").strip()
    dec = _parse_decimal(cleaned)
    return cleaned if dec is not None else ""


def _header_indices(cells: Sequence[str]) -> dict[str, int] | None:
    lowered = [c.strip().lower() for c in cells]
    joined = " ".join(lowered)
    if "investor" not in joined and "name" not in joined:
        return None
    if not any("share" in c or "amount" in c for c in lowered):
        return None
    mapping: dict[str, int] = {}
    for idx, col in enumerate(lowered):
        if ("investor" in col or "name" in col) and "name" not in mapping:
            mapping["name"] = idx
        elif "category" in col and "category" not in mapping:
            mapping["category"] = idx
        elif "share" in col and "shares" not in mapping:
            mapping["shares"] = idx
        elif "price" in col and "price" not in mapping:
            mapping["price"] = idx
        elif "amount" in col and "amount" not in mapping:
            mapping["amount"] = idx
        elif "scheme" in col and "scheme_count" not in mapping:
            mapping["scheme_count"] = idx
    return mapping if "name" in mapping and "shares" in mapping and "amount" in mapping else None


def _row_cells(line: str) -> list[str]:
    if "|" in line:
        return [c.strip() for c in line.split("|")]
    if "\t" in line:
        return [c.strip() for c in line.split("\t")]
    return [c.strip() for c in re.split(r"\s{2,}", line.strip())]


def _match_heading_category(line: str) -> str | None:
    stripped = line.strip()
    if "|" in stripped or "\t" in stripped:
        return None
    if (
        (
            _HEADING_CATEGORY_RE.match(stripped)
            or any(p.search(stripped) for p, _ in _CATEGORY_RULES)
        )
        and len(stripped) <= 100
        and not any(ch.isdigit() for ch in stripped)
    ):
        return stripped
    return None


def _extract_total_values(
    cells: Sequence[str], cols: dict[str, int]
) -> tuple[Decimal | None, Decimal | None]:
    shares_val = _parse_decimal(cells[cols["shares"]]) if cols["shares"] < len(cells) else None
    amount_val = _parse_decimal(cells[cols["amount"]]) if cols["amount"] < len(cells) else None
    if shares_val is None or amount_val is None:
        nums = [d for c in cells[1:] if (d := _parse_decimal(c)) is not None]
        if shares_val is None and nums:
            shares_val = nums[0]
        if amount_val is None and len(nums) >= 2:
            amount_val = nums[-1]
    return shares_val, amount_val


def read_anchor_table(
    pages: Sequence[str],
    *,
    expected_total_shares: Decimal | None = None,
    expected_total_amount: Decimal | None = None,
) -> AnchorTableResult:
    """Parse anchor investor tables across pages and run row and total footing checks."""
    investors: list[AnchorInvestorEntry] = []
    notes: list[str] = []
    conflicts: list[ConflictItem] = []
    cols: dict[str, int] | None = None
    heading = ""
    total_shares = expected_total_shares
    total_amount = expected_total_amount

    for page_idx, page_text in enumerate(pages):
        for raw_line in page_text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if _NOTE_RE.match(line):
                notes.append(line)
                continue
            cells = _row_cells(line)
            if len(cells) < 2:
                maybe_heading = _match_heading_category(line)
                if maybe_heading is not None:
                    heading = maybe_heading
                continue
            maybe_cols = _header_indices(cells)
            if maybe_cols is not None:
                cols = maybe_cols
                continue
            if cols is None:
                continue
            first = cells[cols["name"]].strip() if cols["name"] < len(cells) else ""
            if _TOTAL_RE.match(first):
                s_val, a_val = _extract_total_values(cells, cols)
                if s_val is not None:
                    total_shares = s_val
                if a_val is not None:
                    total_amount = a_val
                continue
            if not first:
                continue
            cat_cell = (
                cells[cols["category"]].strip()
                if "category" in cols and cols["category"] < len(cells)
                else ""
            )
            shares_raw = cells[cols["shares"]].strip() if cols["shares"] < len(cells) else ""
            price_raw = (
                cells[cols["price"]].strip()
                if "price" in cols and cols["price"] < len(cells)
                else ""
            )
            amount_raw = cells[cols["amount"]].strip() if cols["amount"] < len(cells) else ""
            schemes_raw = (
                cells[cols["scheme_count"]].strip()
                if "scheme_count" in cols and cols["scheme_count"] < len(cells)
                else ""
            )
            shares_dec = _parse_decimal(shares_raw)
            price_dec = _parse_decimal(price_raw)
            amount_dec = _parse_decimal(amount_raw)
            if shares_dec is None or amount_dec is None:
                continue

            entry = AnchorInvestorEntry(
                name=first,
                category=map_investor_category(
                    explicit_cell=cat_cell,
                    section_heading=heading,
                    investor_name=first,
                ),
                shares=_norm_int_str(shares_raw),
                price=_norm_dec_str(price_raw) if price_dec is not None else "",
                amount=_norm_dec_str(amount_raw),
                scheme_count=_norm_int_str(schemes_raw) if schemes_raw else "",
                page_index=page_idx,
                quote=line[:300],
            )
            investors.append(entry)

            if price_dec is not None and shares_dec * price_dec != amount_dec:
                conflicts.append(
                    ConflictItem(
                        kind="FOOTING",
                        field_key="anchor.investors",
                        period_key=STATIC,
                        scope=first,
                        page_a=page_idx,
                        page_b=page_idx,
                        value_a=shares_dec * price_dec,
                        value_b=amount_dec,
                        detail=(
                            f"{first}: shares * price ({shares_dec * price_dec}) "
                            f"!= printed amount ({amount_dec})"
                        ),
                    )
                )

    sum_shares = sum((Decimal(item.shares) for item in investors), Decimal(0))
    sum_amounts = sum((Decimal(item.amount) for item in investors), Decimal(0))
    last_page = investors[-1].page_index if investors else 0
    if total_shares is not None and investors and sum_shares != total_shares:
        conflicts.append(
            ConflictItem(
                kind="FOOTING",
                field_key="anchor.total_shares",
                period_key=STATIC,
                scope=None,
                page_a=investors[0].page_index,
                page_b=last_page,
                value_a=sum_shares,
                value_b=total_shares,
                detail=f"sum(shares)={sum_shares} != anchor.total_shares={total_shares}",
            )
        )
    if total_amount is not None and investors and sum_amounts != total_amount:
        conflicts.append(
            ConflictItem(
                kind="FOOTING",
                field_key="anchor.total_amount",
                period_key=STATIC,
                scope=None,
                page_a=investors[0].page_index,
                page_b=last_page,
                value_a=sum_amounts,
                value_b=total_amount,
                detail=f"sum(amounts)={sum_amounts} != anchor.total_amount={total_amount}",
            )
        )

    return AnchorTableResult(
        investors=tuple(investors),
        investors_json=json.dumps([i.to_contract_dict() for i in investors]),
        total_shares=total_shares,
        total_amount=total_amount,
        notes=tuple(notes),
        conflicts=tuple(conflicts),
    )
