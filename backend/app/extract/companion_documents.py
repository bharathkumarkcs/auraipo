"""Rule-based extractors for the five companion documents (Task A15).

Covers: ANCHOR_LETTER (rank 3), EXCHANGE_ISSUE_INFO (rank 2), POST_ANCHOR_PARAMETERS (rank 2),
RATING_RATIONALE (rank 5), and PRICE_BAND_AD (rank 2). Every extracted item keeps its
document type, source rank, page index, verbatim quote, and source="RULE". Missing expected
fields return status="NOT_FOUND" and value=None; nothing is invented or picked across documents.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from app.conflicts.detector import PER_SHARE
from app.conflicts.detector import Candidate as ConflictCandidate
from app.extract.facts_common import FOUND, NOT_DISCLOSED, fact_unit
from app.extract.rating_financials import read_key_financial_indicators
from app.vault.registry import DEFAULT_TIERS, DocType

NOT_FOUND = "NOT_FOUND"

_MONTHS: dict[str, int] = {
    name: idx
    for idx, name in enumerate(
        (
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ),
        start=1,
    )
}
_MONTH_PAT = "|".join(_MONTHS)
_DATE_MDY = re.compile(rf"\b(?P<m>{_MONTH_PAT})\s*(?P<d>\d{{1,2}}),?\s*(?P<y>\d{{4}})\b", re.I)
_DATE_DMY = re.compile(rf"\b(?P<d>\d{{1,2}})\s+(?P<m>{_MONTH_PAT}),?\s+(?P<y>\d{{4}})\b", re.I)
_DATE_ISO = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")

# Some PDF fonts print the rupee sign as a backtick, so it counts as a currency mark too.
_CUR = r"(?:₹|`|Rs\.?|INR|रु\.?)"
_PRICE_BAND_RE = re.compile(
    r"(?:Price\s*Band|मूल्य\s*बैंड|प्राइस\s*बैंड)[^:\n]*[:\-]?\s*(?:" + _CUR + r"|R(?=\d))?\s*"
    r"([\d,]+(?:\.\d+)?)\s*(?:to|से|[-–])\s*" + _CUR + r"?\s*([\d,]+(?:\.\d+)?)",
    re.I,
)
_FLOOR_RE = re.compile(
    r"(?:Floor\s+Price|Lower\s+Price\s+Band|निम्न\s*मूल्य|न्यूनतम\s*मूल्य)[^:\n]*[:\-]\s*"
    + _CUR
    + r"?\s*([\d,]+(?:\.\d+)?)",
    re.I,
)
_CAP_RE = re.compile(
    r"(?:Cap\s+Price|Upper\s+Price\s+Band|ऊपरी\s*मूल्य|अधिकतम\s*मूल्य)[^:\n]*[:\-]\s*"
    + _CUR
    + r"?\s*([\d,]+(?:\.\d+)?)",
    re.I,
)
_LOT_SIZE_RE = re.compile(
    r"(?:Lot\s+Size(?:\s*/\s*Bid\s+Lot)?|Bid\s+Lot)[^:\n]*[:\-]\s*([\d,]+)\s*(?:Equity\s+Shares)?",
    re.I,
)
# Standard advertisement wording: "Bids can be made for a minimum of N Equity Shares".
_LOT_MINIMUM_RE = re.compile(
    r"Bids?\s*can\s*be\s*made\s*for\s*a\s*minimum\s*of\s*([\d,]+)\s*Equity\s*Shares",
    re.I,
)
# The same lot, from the rest of that sentence: "... and in multiples of N Equity Shares".
_LOT_MULTIPLES_RE = re.compile(r"in\s*multiples\s*of\s*([\d,]+)\s*Equity\s*Shares", re.I)
# Floor/cap table of an advertisement, amounts in million: the offer for sale row.
_OFS_ROW_RE = re.compile(
    r"^Offer\s*for\s*Sale\s+([\d,]+)\s+([\d,]+(?:\.\d+)?)\*?\s+([\d,]+)\s+([\d,]+(?:\.\d+)?)\*?\s*$",
    re.I,
)
_IN_MILLION_RE = re.compile(r"in\s*million", re.I)
_ANCHOR_BID_DATE_RE = re.compile(
    r"Anchor\s+Investor\s+Bid(?:ding)?(?:\s*/\s*Offer)?\s+(?:Date|Period)[^:\n]*[:\-]\s*([^\n]+)",
    re.I,
)
_EMPLOYEE_DISCOUNT_RE = re.compile(
    r"employee\s+discount\s+of\s+" + _CUR + r"?\s*([\d,]+(?:\.\d+)?)\s+per\s+Equity\s+Share",
    re.I,
)
# The P/E sentence of an advertisement often wraps, so these are read across line breaks.
_PE_AT_CAP_RE = re.compile(
    r"upper\s+end\s+of\s+the\s+price\s+band\s+is\s+([\d,]+(?:\.\d+)?)\s+times", re.I
)
_PE_AT_FLOOR_RE = re.compile(
    r"lower\s+end\s+of\s+the\s+price\s+band\s+is\s+([\d,]+(?:\.\d+)?)\s+times", re.I
)
# Row of the floor/cap table: shares and amount at the floor price, then at the cap price.
_POST_OFFER_MCAP_RE = re.compile(
    r"Post[-\s]?Offer\s+market\s+capitali[sz]ation\s+of\s+the\s+Company\s+"
    r"([\d,]+)\s+[\d,]+(?:\.\d+)?\*?\s+([\d,]+)\s+[\d,]+(?:\.\d+)?",
    re.I,
)
_CONTACT_TAIL = re.compile(r",?\s*\b(?:Tel|Telephone|Phone|Fax|E-?mail)\b\s*[:.]", re.I)
_ONLY_LINKS = re.compile(
    r"(?:(?:https?://|www\.)\S+[\s,;.]*(?:and\s+|&\s+)?)+(?:respectively)?[\s,;.]*",
    re.I,
)
_OPEN_DATE_RE = re.compile(
    r"(?:Issue\s+Open(?:s|ing)?\s+Date|Bid\s*/\s*Offer\s*Opens?\s*On)[^:\n]*[:\-]\s*([^\n]+)",
    re.I,
)
_CLOSE_DATE_RE = re.compile(
    r"(?:Issue\s+Clos(?:e|es|ing)\s+Date|Bid\s*/\s*Offer\s*Closes?\s*On)[^:\n]*[:\-]\s*([^\n]+)",
    re.I,
)
_EXCHANGE_RE = re.compile(
    r"(?:Listing\s+Exchange(?:s)?|Designated\s+Stock\s+Exchange|Stock\s+Exchange(?:s)?)[^:\n]*[:\-]\s*([^\n]+)",
    re.I,
)
_ISSUE_SIZE_RE = re.compile(
    r"(?:Total\s+(?:Issue|Offer)\s+Size(?:\s*\([^)]+\))?)[^:\n]*[:\-]\s*(?:₹|Rs\.?|INR)?\s*([\d,]+(?:\.\d+)?)",
    re.I,
)
_BRLM_RE = re.compile(
    r"(?:Book\s+Running\s+Lead\s+Managers?|BRLMs?|Lead\s+Managers?)[^:\n]*[:\-]\s*([^\n]+)",
    re.I,
)
_ANCHOR_DATE_RE = re.compile(
    r"(?:Anchor\s+Investor\s+(?:Bid\s*/\s*Offer|Allotment)\s+Date|Allotment\s+Date)[^:\n]*[:\-]\s*([^\n]+)",
    re.I,
)
_ANCHOR_PRICE_RE = re.compile(
    r"(?:Anchor\s+(?:Investor\s+)?(?:Allocation\s+)?Price|Issue\s+Price)[^:\n]*[:\-]\s*"
    r"(?:₹|Rs\.?|INR)?\s*([\d,]+(?:\.\d+)?)",
    re.I,
)
_ANCHOR_SHARES_RE = re.compile(
    r"(?:Total\s+Equity\s+Shares\s+Allocated\s+to\s+Anchor\s+Investors|"
    r"Anchor\s+Allotment\s+Shares|Anchor\s+Portion\s+Shares)[^:\n]*[:\-]\s*([\d,]+)",
    re.I,
)
_ANCHOR_AMOUNT_RE = re.compile(
    r"(?:Total\s+Anchor\s+(?:Investor\s+)?Allocation\s+Amount|Anchor\s+Amount)[^:\n]*[:\-]\s*"
    r"(?:₹|Rs\.?|INR)?\s*([\d,]+(?:\.\d+)?)",
    re.I,
)
_LOCKIN_30_RE = re.compile(
    r"30\s*Days?\s*Lock[-\s]?in\s+Shares[^:\n]*[:\-]\s*([\d,]+)",
    re.I,
)
_LOCKIN_90_RE = re.compile(
    r"90\s*Days?\s*Lock[-\s]?in\s+Shares[^:\n]*[:\-]\s*([\d,]+)",
    re.I,
)
_POST_ANCHOR_SHARES_RE = re.compile(
    r"Post[-\s]?Anchor\s+(?:Equity\s+)?Shares[^:\n]*[:\-]\s*([\d,]+)",
    re.I,
)
_RATING_AGENCY_RE = re.compile(r"Rating\s+Agency[^:\n]*[:\-]\s*([^\n]+)", re.I)
_RATING_GRADE_RE = re.compile(r"(?:Rating\s+Grade|Credit\s+Rating)[^:\n]*[:\-]\s*([^\n]+)", re.I)
_RATING_OUTLOOK_RE = re.compile(r"(?:Rating\s+Outlook|Outlook)[^:\n]*[:\-]\s*([^\n]+)", re.I)
_RATING_DATE_RE = re.compile(r"(?:Rating\s+Date|Date\s+of\s+Rating)[^:\n]*[:\-]\s*([^\n]+)", re.I)
_RATING_VALIDITY_RE = re.compile(r"(?:Rating\s+Validity|Validity)[^:\n]*[:\-]\s*([^\n]+)", re.I)

EXPECTED_KEYS_BY_DOC_TYPE: dict[DocType, tuple[str, ...]] = {
    DocType.ANCHOR_LETTER: (
        "anchor.total_shares",
        "anchor.total_amount",
        "anchor.price",
        "anchor.allotment_date",
        "anchor.lockin_30_shares",
        "anchor.lockin_90_shares",
    ),
    DocType.EXCHANGE_ISSUE_INFO: (
        "issue.price_band_floor",
        "issue.price_band_cap",
        "issue.lot_size",
        "issue.open_date",
        "issue.close_date",
        "issuer.listing_exchanges",
        "issue.total_size_gross",
    ),
    DocType.POST_ANCHOR_PARAMETERS: (
        "anchor.post_anchor_shares",
        "anchor.total_shares",
        "anchor.price",
    ),
    DocType.RATING_RATIONALE: (
        "rating.agency",
        "rating.grade",
        "rating.outlook",
        "rating.date",
        "rating.validity",
    ),
    DocType.PRICE_BAND_AD: (
        "issue.price_band_floor",
        "issue.price_band_cap",
        "issue.lot_size",
        "issue.open_date",
        "issue.close_date",
        "issuer.brlm",
    ),
}


@dataclass(frozen=True)
class CompanionCandidate:
    """One extracted companion-document candidate (no silent resolution across documents)."""

    key: str
    value: str | None
    page_index: int
    quote: str
    doc_type: DocType
    source_rank: int
    document_id: str = ""
    source: Literal["RULE"] = "RULE"
    status: str = FOUND
    decimal_value: Decimal | None = None
    unit: str = ""
    period: str = ""  # "" (a fact of the issue) or a period key such as FULL_YEAR:2026-03-31
    scope: str = ""  # consolidated | standalone | "" when the document does not say
    caveat: str = ""
    flags: tuple[str, ...] = ()

    def detector_unit(self) -> str:
        """The unit name the conflict detector and the candidate store use for this value."""
        return _detector_unit(self.key, self.unit)

    def to_conflict_candidate(
        self, candidate_id: str, *, unit_override: str | None = None
    ) -> ConflictCandidate | None:
        """Convert a numeric candidate to the conflict detector shape preserving source rank."""
        if self.decimal_value is None:
            return None
        resolved_unit = unit_override or _detector_unit(self.key, self.unit)
        return ConflictCandidate(
            candidate_id=candidate_id,
            field_key=self.key,
            document_id=self.document_id or self.doc_type.value,
            authority_tier=self.source_rank,
            value=self.decimal_value,
            unit=resolved_unit,
            pdf_page_index=self.page_index,
        )


def _detector_unit(key: str, unit: str) -> str:
    lowered = unit.lower()
    if "per share" in lowered or key in {
        "issue.price_band_floor",
        "issue.price_band_cap",
        "anchor.price",
        "issue.final_price",
    }:
        return PER_SHARE
    if lowered == "shares":
        return "SHARES"
    if lowered == "times":
        return "TIMES"
    if "crore" in lowered:
        return "CRORE"
    if "million" in lowered:
        return "MILLION"
    if "lakh" in lowered:
        return "LAKH"
    return "INR"


def _to_decimal(raw: str) -> Decimal | None:
    cleaned = raw.replace(",", "").strip()
    if not cleaned:
        return None
    try:
        val = Decimal(cleaned)
    except InvalidOperation:
        return None
    return val if val.is_finite() else None


def _iso_date(text: str) -> str | None:
    iso = _DATE_ISO.search(text)
    if iso:
        return iso.group(1)
    for pattern in (_DATE_MDY, _DATE_DMY):
        match = pattern.search(text)
        if match:
            month = _MONTHS[match.group("m").lower()]
            try:
                return date(int(match.group("y")), month, int(match.group("d"))).isoformat()
            except ValueError:
                continue
    return None


def _unit_from_line(key: str, line: str) -> str:
    lowered = line.lower()
    if "crore" in lowered:
        return "INR crore"
    if "lakh" in lowered:
        return "INR lakh"
    if "million" in lowered:
        return "INR million"
    if "per equity share" in lowered or "per share" in lowered:
        return "INR per share"
    return fact_unit(key)


def _make_found(
    *,
    key: str,
    value: str,
    decimal_value: Decimal | None,
    page_index: int,
    quote: str,
    doc_type: DocType,
    source_rank: int,
    document_id: str,
    unit: str = "",
) -> CompanionCandidate:
    return CompanionCandidate(
        key=key,
        value=value,
        decimal_value=decimal_value,
        page_index=page_index,
        quote=quote.strip()[:300],
        doc_type=doc_type,
        source_rank=source_rank,
        document_id=document_id,
        status=FOUND,
        unit=unit or fact_unit(key),
    )


def _scan_numeric(
    pages: Sequence[str],
    pattern: re.Pattern[str],
    *,
    key: str,
    doc_type: DocType,
    source_rank: int,
    document_id: str,
) -> CompanionCandidate | None:
    for page_idx, text in enumerate(pages):
        for line in text.splitlines():
            match = pattern.search(line)
            if match:
                raw = match.group(1)
                dec = _to_decimal(raw)
                if dec is None:
                    continue
                return _make_found(
                    key=key,
                    value=raw.replace(",", "").strip(),
                    decimal_value=dec,
                    page_index=page_idx,
                    quote=line.strip(),
                    doc_type=doc_type,
                    source_rank=source_rank,
                    document_id=document_id,
                    unit=_unit_from_line(key, line),
                )
    return None


def _scan_page_numeric(
    pages: Sequence[str],
    pattern: re.Pattern[str],
    *,
    key: str,
    unit: str,
    doc_type: DocType,
    source_rank: int,
    document_id: str,
) -> CompanionCandidate | None:
    """Like `_scan_numeric`, but the match may run across line breaks within one page."""
    for page_idx, text in enumerate(pages):
        match = pattern.search(text)
        if not match:
            continue
        dec = _to_decimal(match.group(1))
        if dec is None:
            continue
        return _make_found(
            key=key,
            value=match.group(1).replace(",", "").strip(),
            decimal_value=dec,
            page_index=page_idx,
            quote=" ".join(match.group(0).split()),
            doc_type=doc_type,
            source_rank=source_rank,
            document_id=document_id,
            unit=unit,
        )
    return None


def _scan_post_offer_shares(
    pages: Sequence[str], *, doc_type: DocType, source_rank: int, document_id: str
) -> CompanionCandidate | None:
    """Post-offer share count from the floor/cap table, only when both columns agree."""
    for page_idx, text in enumerate(pages):
        for line in text.splitlines():
            match = _POST_OFFER_MCAP_RE.search(line)
            if not match:
                continue
            at_floor, at_cap = _to_decimal(match.group(1)), _to_decimal(match.group(2))
            if at_floor is None or at_floor != at_cap:
                continue
            return _make_found(
                key="cap.post_issue_shares",
                value=match.group(1).replace(",", ""),
                decimal_value=at_floor,
                page_index=page_idx,
                quote=line.strip(),
                doc_type=doc_type,
                source_rank=source_rank,
                document_id=document_id,
                unit="shares",
            )
    return None


def _scan_text_or_date(
    pages: Sequence[str],
    pattern: re.Pattern[str],
    *,
    key: str,
    doc_type: DocType,
    source_rank: int,
    document_id: str,
    is_date: bool = False,
) -> CompanionCandidate | None:
    for page_idx, text in enumerate(pages):
        for line in text.splitlines():
            match = pattern.search(line)
            if match:
                raw = match.group(1).strip()
                if not raw:
                    continue
                if raw in {"[●]", "Not Applicable", "N/A", "NA"}:
                    return CompanionCandidate(
                        key=key,
                        value=None,
                        page_index=page_idx,
                        quote=line.strip()[:300],
                        doc_type=doc_type,
                        source_rank=source_rank,
                        document_id=document_id,
                        status=NOT_DISCLOSED,
                    )
                if not is_date and _ONLY_LINKS.fullmatch(raw):
                    continue  # a list of web addresses is not a name
                if not is_date:
                    raw = _CONTACT_TAIL.split(raw, maxsplit=1)[0].strip(" ,;")
                value = _iso_date(raw) if is_date else raw
                if value is None:
                    continue
                return _make_found(
                    key=key,
                    value=value,
                    decimal_value=None,
                    page_index=page_idx,
                    quote=line.strip(),
                    doc_type=doc_type,
                    source_rank=source_rank,
                    document_id=document_id,
                )
    return None


def _scan_price_band(
    pages: Sequence[str],
    *,
    doc_type: DocType,
    source_rank: int,
    document_id: str,
) -> dict[str, CompanionCandidate]:
    found: dict[str, CompanionCandidate] = {}
    for page_idx, text in enumerate(pages):
        for line in text.splitlines():
            match = _PRICE_BAND_RE.search(line)
            if match:
                raw_floor, raw_cap = match.group(1), match.group(2)
                dec_floor, dec_cap = _to_decimal(raw_floor), _to_decimal(raw_cap)
                if dec_floor is not None and "issue.price_band_floor" not in found:
                    found["issue.price_band_floor"] = _make_found(
                        key="issue.price_band_floor",
                        value=raw_floor.replace(",", "").strip(),
                        decimal_value=dec_floor,
                        page_index=page_idx,
                        quote=line.strip(),
                        doc_type=doc_type,
                        source_rank=source_rank,
                        document_id=document_id,
                        unit="INR per share",
                    )
                if dec_cap is not None and "issue.price_band_cap" not in found:
                    found["issue.price_band_cap"] = _make_found(
                        key="issue.price_band_cap",
                        value=raw_cap.replace(",", "").strip(),
                        decimal_value=dec_cap,
                        page_index=page_idx,
                        quote=line.strip(),
                        doc_type=doc_type,
                        source_rank=source_rank,
                        document_id=document_id,
                        unit="INR per share",
                    )
    if "issue.price_band_floor" not in found:
        cand = _scan_numeric(
            pages,
            _FLOOR_RE,
            key="issue.price_band_floor",
            doc_type=doc_type,
            source_rank=source_rank,
            document_id=document_id,
        )
        if cand is not None:
            found["issue.price_band_floor"] = cand
    if "issue.price_band_cap" not in found:
        cand = _scan_numeric(
            pages,
            _CAP_RE,
            key="issue.price_band_cap",
            doc_type=doc_type,
            source_rank=source_rank,
            document_id=document_id,
        )
        if cand is not None:
            found["issue.price_band_cap"] = cand
    return found


def _with_missing(
    doc_type: DocType,
    found: Mapping[str, CompanionCandidate],
    *,
    source_rank: int,
    document_id: str,
) -> list[CompanionCandidate]:
    expected = EXPECTED_KEYS_BY_DOC_TYPE[doc_type]
    out: list[CompanionCandidate] = []
    for key in expected:
        if key in found:
            out.append(found[key])
        else:
            out.append(
                CompanionCandidate(
                    key=key,
                    value=None,
                    page_index=0,
                    quote="",
                    doc_type=doc_type,
                    source_rank=source_rank,
                    document_id=document_id,
                    status=NOT_FOUND,
                )
            )
    for key, cand in found.items():
        if key not in expected:
            out.append(cand)
    return out


def read_anchor_letter(
    pages: Sequence[str], *, document_id: str = "", source_rank: int | None = None
) -> list[CompanionCandidate]:
    rank = DEFAULT_TIERS[DocType.ANCHOR_LETTER] if source_rank is None else source_rank
    doc = DocType.ANCHOR_LETTER
    found: dict[str, CompanionCandidate] = {}
    specs: list[tuple[str, re.Pattern[str], bool, bool]] = [
        ("anchor.total_shares", _ANCHOR_SHARES_RE, True, False),
        ("anchor.total_amount", _ANCHOR_AMOUNT_RE, True, False),
        ("anchor.price", _ANCHOR_PRICE_RE, True, False),
        ("anchor.allotment_date", _ANCHOR_DATE_RE, False, True),
        ("anchor.lockin_30_shares", _LOCKIN_30_RE, True, False),
        ("anchor.lockin_90_shares", _LOCKIN_90_RE, True, False),
    ]
    for key, pat, numeric, is_date in specs:
        cand = (
            _scan_numeric(
                pages,
                pat,
                key=key,
                doc_type=doc,
                source_rank=rank,
                document_id=document_id,
            )
            if numeric
            else _scan_text_or_date(
                pages,
                pat,
                key=key,
                doc_type=doc,
                source_rank=rank,
                document_id=document_id,
                is_date=is_date,
            )
        )
        if cand is not None:
            found[key] = cand
    return _with_missing(doc, found, source_rank=rank, document_id=document_id)


def read_exchange_issue_info(
    pages: Sequence[str], *, document_id: str = "", source_rank: int | None = None
) -> list[CompanionCandidate]:
    rank = DEFAULT_TIERS[DocType.EXCHANGE_ISSUE_INFO] if source_rank is None else source_rank
    doc = DocType.EXCHANGE_ISSUE_INFO
    found = _scan_price_band(pages, doc_type=doc, source_rank=rank, document_id=document_id)
    specs: list[tuple[str, re.Pattern[str], bool, bool]] = [
        ("issue.lot_size", _LOT_SIZE_RE, True, False),
        ("issue.open_date", _OPEN_DATE_RE, False, True),
        ("issue.close_date", _CLOSE_DATE_RE, False, True),
        ("issuer.listing_exchanges", _EXCHANGE_RE, False, False),
        ("issue.total_size_gross", _ISSUE_SIZE_RE, True, False),
    ]
    for key, pat, numeric, is_date in specs:
        cand = (
            _scan_numeric(
                pages,
                pat,
                key=key,
                doc_type=doc,
                source_rank=rank,
                document_id=document_id,
            )
            if numeric
            else _scan_text_or_date(
                pages,
                pat,
                key=key,
                doc_type=doc,
                source_rank=rank,
                document_id=document_id,
                is_date=is_date,
            )
        )
        if cand is not None:
            found[key] = cand
    return _with_missing(doc, found, source_rank=rank, document_id=document_id)


def read_post_anchor_parameters(
    pages: Sequence[str], *, document_id: str = "", source_rank: int | None = None
) -> list[CompanionCandidate]:
    rank = DEFAULT_TIERS[DocType.POST_ANCHOR_PARAMETERS] if source_rank is None else source_rank
    doc = DocType.POST_ANCHOR_PARAMETERS
    found: dict[str, CompanionCandidate] = {}
    for key, pat in (
        ("anchor.post_anchor_shares", _POST_ANCHOR_SHARES_RE),
        ("anchor.total_shares", _ANCHOR_SHARES_RE),
        ("anchor.price", _ANCHOR_PRICE_RE),
    ):
        cand = _scan_numeric(
            pages, pat, key=key, doc_type=doc, source_rank=rank, document_id=document_id
        )
        if cand is not None:
            found[key] = cand
    return _with_missing(doc, found, source_rank=rank, document_id=document_id)


def read_rating_rationale(
    pages: Sequence[str], *, document_id: str = "", source_rank: int | None = None
) -> list[CompanionCandidate]:
    rank = DEFAULT_TIERS[DocType.RATING_RATIONALE] if source_rank is None else source_rank
    doc = DocType.RATING_RATIONALE
    found: dict[str, CompanionCandidate] = {}
    for key, pat, is_date in (
        ("rating.agency", _RATING_AGENCY_RE, False),
        ("rating.grade", _RATING_GRADE_RE, False),
        ("rating.outlook", _RATING_OUTLOOK_RE, False),
        ("rating.date", _RATING_DATE_RE, True),
        ("rating.validity", _RATING_VALIDITY_RE, False),
    ):
        cand = _scan_text_or_date(
            pages,
            pat,
            key=key,
            doc_type=doc,
            source_rank=rank,
            document_id=document_id,
            is_date=is_date,
        )
        if cand is not None:
            found[key] = cand
    figures = [
        CompanionCandidate(
            key=f.key, value=f.raw.replace(",", ""), decimal_value=f.value,
            page_index=f.page_index, quote=f.quote, doc_type=doc, source_rank=rank,
            document_id=document_id, status=FOUND, unit=f.unit, period=f.period_key,
            scope=f.scope,
        )
        for f in read_key_financial_indicators(pages)
    ]  # fmt: skip
    return _with_missing(doc, found, source_rank=rank, document_id=document_id) + figures


def prints_offer_terms(text: str) -> bool:
    """True when the page prints the advert's offer terms (price band, bid lot or bid dates).

    An advert prints them on its first page; the pages after it repeat the offer document.
    """
    return any(
        pattern.search(text) is not None
        for pattern in (_PRICE_BAND_RE, _LOT_MINIMUM_RE, _LOT_MULTIPLES_RE, _OPEN_DATE_RE)
    )


def read_price_band_ad(
    pages: Sequence[str], *, document_id: str = "", source_rank: int | None = None
) -> list[CompanionCandidate]:
    rank = DEFAULT_TIERS[DocType.PRICE_BAND_AD] if source_rank is None else source_rank
    doc = DocType.PRICE_BAND_AD
    found = _scan_price_band(pages, doc_type=doc, source_rank=rank, document_id=document_id)
    for key, pat, numeric, is_date in (
        ("issue.lot_size", _LOT_SIZE_RE, True, False),
        ("issue.open_date", _OPEN_DATE_RE, False, True),
        ("issue.close_date", _CLOSE_DATE_RE, False, True),
        ("issue.anchor_bid_date", _ANCHOR_BID_DATE_RE, False, True),
        ("issuer.brlm", _BRLM_RE, False, False),
    ):
        cand = (
            _scan_numeric(
                pages,
                pat,
                key=key,
                doc_type=doc,
                source_rank=rank,
                document_id=document_id,
            )
            if numeric
            else _scan_text_or_date(
                pages,
                pat,
                key=key,
                doc_type=doc,
                source_rank=rank,
                document_id=document_id,
                is_date=is_date,
            )
        )
        if cand is not None:
            found[key] = cand
    found.update(_read_ad_extras(pages, found, doc=doc, rank=rank, document_id=document_id))
    return _with_missing(doc, found, source_rank=rank, document_id=document_id)


def _read_ad_extras(
    pages: Sequence[str],
    found: Mapping[str, CompanionCandidate],
    *,
    doc: DocType,
    rank: int,
    document_id: str,
) -> dict[str, CompanionCandidate]:
    """Facts printed in the standard advertisement layout beyond the labelled lines."""
    extras: dict[str, CompanionCandidate] = {}
    page_rules = (
        ("issue.lot_size", _LOT_MINIMUM_RE, "shares"),
        ("issue.lot_size", _LOT_MULTIPLES_RE, "shares"),
        ("issue.employee_discount_per_share", _EMPLOYEE_DISCOUNT_RE, "INR per share"),
        ("val.pe_at_cap_disclosed", _PE_AT_CAP_RE, "times"),
        ("val.pe_at_floor_disclosed", _PE_AT_FLOOR_RE, "times"),
    )
    for key, pattern, unit in page_rules:
        if key in found or key in extras:
            continue
        cand = _scan_page_numeric(
            pages, pattern, key=key, unit=unit, doc_type=doc, source_rank=rank,
            document_id=document_id,
        )  # fmt: skip
        if cand is not None:
            extras[key] = cand
    shares = _scan_post_offer_shares(pages, doc_type=doc, source_rank=rank, document_id=document_id)
    if shares is not None:
        extras[shares.key] = shares
    if "issue.ofs_amount" not in found:
        ofs = _scan_ofs_amount(pages, doc_type=doc, source_rank=rank, document_id=document_id)
        if ofs is not None:
            extras[ofs.key] = ofs
    return extras


def _scan_ofs_amount(
    pages: Sequence[str], *, doc_type: DocType, source_rank: int, document_id: str
) -> CompanionCandidate | None:
    """The offer for sale amount at the cap price, from the floor/cap table of an advert.

    The row prints shares and amount at the floor price, then at the cap price; the table
    heading on the same page gives the unit ("in million"). Without that heading the row is not
    read, because the amount would have no unit.
    """
    for page_idx, text in enumerate(pages):
        if not _IN_MILLION_RE.search(text):
            continue
        for line in text.splitlines():
            row = _OFS_ROW_RE.match(line.strip())
            if row is None or row.group(1) != row.group(3):
                continue
            dec = _to_decimal(row.group(4))
            if dec is None:
                continue
            return _make_found(
                key="issue.ofs_amount", value=row.group(4).replace(",", ""), decimal_value=dec,
                page_index=page_idx, quote=line.strip(), doc_type=doc_type,
                source_rank=source_rank, document_id=document_id, unit="INR million",
            )  # fmt: skip
    return None


_READERS = {
    DocType.ANCHOR_LETTER: read_anchor_letter,
    DocType.ANCHOR_ALLOCATION: read_anchor_letter,
    DocType.EXCHANGE_ISSUE_INFO: read_exchange_issue_info,
    DocType.NSE_ISSUE_INFO: read_exchange_issue_info,
    DocType.POST_ANCHOR_PARAMETERS: read_post_anchor_parameters,
    DocType.POST_ANCHOR: read_post_anchor_parameters,
    DocType.RATING_RATIONALE: read_rating_rationale,
    DocType.PRICE_BAND_AD: read_price_band_ad,
}


SUPPORTED_COMPANION_TYPES: frozenset[DocType] = frozenset(_READERS)


def read_companion_document(
    doc_type: DocType,
    pages: Sequence[str],
    *,
    document_id: str = "",
    tiers: Mapping[DocType, int] = DEFAULT_TIERS,
) -> list[CompanionCandidate]:
    """Read any companion document type returning FOUND/NOT_DISCLOSED/NOT_FOUND candidates."""
    reader = _READERS.get(doc_type)
    if reader is None:
        raise ValueError(f"unsupported companion document type: {doc_type.value}")
    found = reader(pages, document_id=document_id, source_rank=tiers.get(doc_type))
    return _merge_layout(doc_type, pages, found, document_id=document_id)


def _merge_layout(
    doc_type: DocType,
    pages: Sequence[str],
    found: list[CompanionCandidate],
    *,
    document_id: str,
) -> list[CompanionCandidate]:
    """Fill fields the labelled reader missed from the document's published layout."""
    from app.extract.companion_layouts import (
        read_layout_facts,
    )  # avoids an import cycle

    rank = found[0].source_rank if found else DEFAULT_TIERS.get(doc_type, 0)
    layout = read_layout_facts(doc_type, pages, source_rank=rank, document_id=document_id)
    merged: list[CompanionCandidate] = []
    seen: set[str] = set()
    for cand in found:
        seen.add(cand.key)
        merged.append(layout[cand.key] if cand.status == NOT_FOUND and cand.key in layout else cand)
    merged.extend(cand for key, cand in layout.items() if key not in seen)
    return [_drop_unreadable_name(cand) for cand in merged]


_NAME_KEYS = frozenset({"issuer.brlm", "issuer.registrar"})
_MAX_WORD_LENGTH = 30  # longer words are run-together scan text, not a name


def _drop_unreadable_name(cand: CompanionCandidate) -> CompanionCandidate:
    """A lead-manager or registrar value made of run-together words is not offered."""
    if cand.key not in _NAME_KEYS or not cand.value:
        return cand
    if max(len(word) for word in cand.value.split()) <= _MAX_WORD_LENGTH:
        return cand
    return replace(cand, value=None, quote="", status=NOT_FOUND, decimal_value=None)


def collect_companion_candidates(
    documents: Sequence[tuple[str, DocType, Sequence[str]]],
    *,
    tiers: Mapping[DocType, int] = DEFAULT_TIERS,
) -> list[CompanionCandidate]:
    """Read multiple companion documents, keeping every candidate across documents side by side."""
    collected: list[CompanionCandidate] = []
    for document_id, doc_type, pages in documents:
        collected.extend(
            read_companion_document(doc_type, pages, document_id=document_id, tiers=tiers)
        )
    return collected
