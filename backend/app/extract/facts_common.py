"""Shared pieces of the text-fact extractors: the Fact record and small text helpers."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from decimal import Decimal

FOUND = "FOUND"
NOT_DISCLOSED = "NOT_DISCLOSED"
BLANK = "[●]"
_ORDINAL_SPLIT = re.compile(r"(\d)\n(st|nd|rd|th)\b")
_MARKS = "^%$@#*+†‡"

_UNIT_BY_BASE_KEY: dict[str, str] = {
    "issue.face_value": "INR per share",
    "issue.price_floor": "INR per share",
    "issue.price_cap": "INR per share",
    "offer.weighted_avg_cost": "INR per share",
    "valuation.eps_basic_weighted_avg": "INR per share",
    "valuation.eps_diluted_weighted_avg": "INR per share",
    "ratio.nav_per_share_disclosed": "INR per share",
    "issue.fresh_shares": "shares",
    "issue.ofs_shares": "shares",
    "issue.employee_reservation_shares": "shares",
    "issue.pre_offer_shares": "shares",
    "issue.post_offer_shares": "shares",
    "capital.authorised_equity_shares": "shares",
    "holding.pre_offer_shares": "shares",
    "cap.pre_issue_shares": "shares",
    "offer.selling_shareholder_shares": "shares",
    "issue.ofs_value": "INR million",
    "issue.offer_expenses": "INR million",
    "issue.employee_max_bid": "INR million",
    "legal.materiality_turnover_2pct": "INR million",
    "legal.materiality_networth_2pct": "INR million",
    "legal.materiality_pat_5pct_avg": "INR million",
    "legal.material_creditor_threshold": "INR million",
    "capital.paid_up_equity_value": "INR",
    "capital.securities_premium_before_offer": "INR",
    "issue.anchor_max_share_of_qib": "percent",
    "issue.mutual_fund_share_net_qib": "percent",
    "issue.nii_min_share_net_offer": "percent",
    "holding.pre_offer_pct": "percent",
    "cap.promoter_pre_pct": "percent",
    "valuation.ronw_weighted_avg": "percent",
    "ratio.ronw_disclosed": "percent",
    "ratio.roe_disclosed": "percent",
    "valuation.peer_pe_highest": "times",
    "valuation.peer_pe_lowest": "times",
    "valuation.peer_pe_average": "times",
    "valuation.pe_at_cap_price": "times",
}


def fact_unit(key: str, status: str = FOUND) -> str:
    """Return canonical unit for a fact key when disclosed, else empty string."""
    if status == NOT_DISCLOSED:
        return ""
    base = key.split("[", 1)[0]
    if base in _UNIT_BY_BASE_KEY:
        return _UNIT_BY_BASE_KEY[base]
    if base.startswith("peer.") and base.endswith(".pe"):
        return "times"
    return ""


_CANONICAL_BY_FACT_UNIT = {
    "shares": "SHARES",
    "INR per share": "INR_PER_SHARE",
    "percent": "PERCENT",
    "times": "TIMES",
}
_PER_SHARE_NAMES = frozenset(
    {"face_value", "price_floor", "price_cap", "price_final", "final_price"}
)


def is_per_share_key(key: str) -> bool:
    """True for per-share amounts (EPS, NAV per share, prices): a table's scale never applies."""
    name = key.split("[", 1)[0].rsplit(".", 1)[-1]
    return name.startswith("eps") or "per_share" in name or name in _PER_SHARE_NAMES


def canonical_unit_for_key(key: str) -> str | None:
    """The storage unit a field's meaning fixes (shares, per share, percent, times), if any."""
    if is_per_share_key(key):
        return "INR_PER_SHARE"
    return _CANONICAL_BY_FACT_UNIT.get(fact_unit(key))


@dataclass(frozen=True)
class PageCandidate:
    """One page-level match for a fact (D10: keep every candidate page; mark one primary)."""

    page_index: int
    evidence: str
    value: str | None = None
    status: str = FOUND
    is_primary: bool = False


@dataclass(frozen=True)
class Fact:
    """One extracted fact. `value` is None only when `status` is NOT_DISCLOSED (blank or [●])."""

    key: str
    value: str | None
    page_index: int
    evidence: str
    status: str = FOUND
    is_primary: bool = True
    candidates: tuple[PageCandidate, ...] = ()
    unit: str = ""
    period: str = ""
    basis: str = ""
    cell: str = ""
    confidence: Decimal = Decimal("0.90")
    confidence_basis: str = "rule"


def one_line(text: str) -> str:
    return " ".join(text.split())


def strip_marks(text: str) -> str:
    """Remove footnote markers (^ % $ @ # * and the like) from the ends of a name or value."""
    return text.strip().strip(_MARKS).strip()


def join_address(text: str) -> str:
    """Join address lines with ', ' and repair a split ordinal (1 then st becomes 1st)."""
    repaired = _ORDINAL_SPLIT.sub(r"\1\2", text)
    return ", ".join(line.strip() for line in repaired.splitlines() if line.strip())


def pick_primary_fact(
    key: str,
    matches: Sequence[tuple[int, str, str | None, str]],
    rank_fn: Callable[[int], int],
    *,
    unit: str = "",
    period: str = "",
    basis: str = "",
    cell: str = "",
) -> Fact:
    """Apply rule D10: keep every candidate page and mark the highest-ranked match primary."""
    deduped: list[tuple[int, str, str | None, str]] = []
    seen_pages: set[int] = set()
    for item in matches:
        if item[0] not in seen_pages:
            seen_pages.add(item[0])
            deduped.append(item)
    best_idx = min(range(len(deduped)), key=lambda i: (rank_fn(deduped[i][0]), i))
    ranked = sorted(
        (
            PageCandidate(
                page_index=page_idx,
                evidence=evidence,
                value=value,
                status=status,
                is_primary=(i == best_idx),
            )
            for i, (page_idx, evidence, value, status) in enumerate(deduped)
        ),
        key=lambda c: (0 if c.is_primary else 1, rank_fn(c.page_index), c.page_index),
    )
    primary = ranked[0]
    resolved_unit = unit or fact_unit(key, primary.status)
    return Fact(
        key=key,
        value=primary.value,
        page_index=primary.page_index,
        evidence=primary.evidence,
        status=primary.status,
        is_primary=True,
        candidates=tuple(ranked),
        unit=resolved_unit,
        period=period,
        basis=basis,
        cell=cell,
    )


def restore_printed_case(value: str, pages: Sequence[str], *, search_pages: int) -> str:
    """A name printed in capitals takes its mixed-case form where the document prints it so.

    Each part of a `; `-joined value is looked up in the first `search_pages` pages, ignoring
    case and line breaks; the first occurrence that has a lowercase letter wins. A part with no
    such occurrence stays as printed.
    """
    restored: list[str] = []
    for part in value.split("; "):
        found = part
        if part.isupper():
            pattern = re.compile(r"\s+".join(re.escape(w) for w in part.split()), re.IGNORECASE)
            for text in pages[:search_pages]:
                match = next(
                    (m for m in pattern.finditer(text) if not m.group(0).isupper()),
                    None,
                )
                if match:
                    found = one_line(match.group(0))
                    break
        restored.append(found)
    return "; ".join(restored)
