"""Claims and coverage for the real-document note sample.

Every claim is built from a cited candidate the reader found. A value that is not printed, or is
printed as a blank, gives no claim. Coverage is reported two ways: strict (every input of a
section is a cited claim) and with stated reasons (strict, plus sections only a person may fill).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal

from app.extract.companion_documents import CompanionCandidate
from app.outputs.note import Claim, NoteTemplate
from app.reading.pipeline import ExtractedCandidate

FILE_NAME = "Tonbo public RHP"
BADGE = "AI DRAFT"
UNVERIFIED = "unverified candidates; reviewer verification required"

SECTION_REASONS: dict[str, str] = {
    "Header Block": "Addressee, sender and subject are written by the reviewer.",
    "Executive Summary": "Needs the issuer name and a revenue candidate.",
    "Business Overview": "A business narrative is written by the reviewer or an AI draft.",
    "Key Business Strategies": "A strategies narrative is written by the reviewer or an AI draft.",
    "Credit Rating": "An equity offer carries no credit rating; no rating rationale is in the public documents.",
    "Proposed By and Checked By": "The proposer and checker are named by the people involved.",
    "Company and Industry Profile": "Needs the issuer name candidate from the offer document.",
    "Issue Details": "Needs the issue type, offer shares and bid dates from the offer document.",
    "Promoter Background": "Needs the promoter names candidate from the offer document.",
    "Limits Table": "The bank's limits are not mapped yet, so no limit is stated.",
    "Current Exposure Summary": "Existing exposure is a reviewer input and is never defaulted.",
    "Proposal": "The proposed amount is a reviewer input and is never defaulted.",
    "Policy Guidelines": "Needs the brief-stated policy verdicts and a profit candidate.",
    "Regulatory Limits": "No regulatory test is mapped to a verdict yet.",
    "Financial Analysis": "Needs a full-year revenue candidate.",
    "Strengths": "A judgement on strengths is written by the reviewer.",
    "Risks": "A judgement on risks is written by the reviewer.",
    "Anchor Assessment": "The anchor allocation letter is not among the public documents for this deal.",
    "Compliance Status": "Needs the brief-stated policy status.",
    "Valuation and Peer Comparison": (
        "Market capitalisation and post-issue P/E need a printed price; the price band is blank."
    ),
    "Other Directors": "The list and profiles of other directors are written by the reviewer.",
    "Key Financial Numbers": "Needs full-year revenue and profit candidates.",
    "Shareholding": "Needs the pre-issue shares and promoter holding candidates.",
    "Recommendation Fields": "Committee view, decision and rationale are human-only blanks.",
}
REVIEWER_OWNED = frozenset(
    {
        "Header Block",
        "Business Overview",
        "Key Business Strategies",
        "Proposed By and Checked By",
        "Other Directors",
        "Current Exposure Summary",
        "Proposal",
        "Strengths",
        "Risks",
        "Recommendation Fields",
    }
)


@dataclass(frozen=True)
class PolicyClaimInput:
    """Brief-stated policy result: text for the table rows, the status and the input page."""

    guidelines: str
    deviation: str
    status: str
    page_index0: int


@dataclass(frozen=True)
class Coverage:
    total: int
    populated: tuple[str, ...]
    partial: tuple[str, ...]
    unpopulated: dict[str, str]
    reviewer_owned: tuple[str, ...]

    @property
    def with_reasons(self) -> int:
        return len(self.populated) + len(self.reviewer_owned)

    @property
    def strict_percent(self) -> Decimal:
        return Decimal(len(self.populated)) / Decimal(self.total) * Decimal(100)

    @property
    def with_reasons_percent(self) -> Decimal:
        return Decimal(self.with_reasons) / Decimal(self.total) * Decimal(100)


def _first(rows: Sequence[ExtractedCandidate], key: str) -> ExtractedCandidate | None:
    return next(
        (r for r in rows if r.field_key.split("[", 1)[0] == key and _usable(r)), None
    )


def _usable(row: ExtractedCandidate) -> bool:
    return row.status == "FOUND" and (
        bool(row.value_text) or row.value_decimal is not None
    )


def _shown(row: ExtractedCandidate) -> str:
    value = row.value_text if row.value_text else str(row.value_decimal)
    return value.replace("{", "(").replace("}", ")")


def _claim(key: str, text: str, lead: ExtractedCandidate) -> Claim:
    return Claim(
        key, f"{text}; {UNVERIFIED}.", BADGE, FILE_NAME, lead.page_index0, "Not available",
        lead.field_key,
    )  # fmt: skip


def _joined(
    rows: Sequence[ExtractedCandidate], parts: Sequence[tuple[str, str]]
) -> tuple[str, ExtractedCandidate] | None:
    found = [
        (label, row) for label, key in parts if (row := _first(rows, key)) is not None
    ]
    if not found:
        return None
    text = "; ".join(
        f"{label}: {_shown(row)} (PDF page {row.page_index0})" for label, row in found
    )
    return text, found[0][1]


_TEXT_SECTIONS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("issuer_name", (("Issuer", "issuer.legal_name"),)),
    (
        "company_profile",
        (
            ("Issuer", "issuer.legal_name"),
            ("Registered office", "issuer.registered_office"),
            ("Corporate identity number", "issuer.cin"),
        ),
    ),
    (
        "issue_details",
        (
            ("Issue type", "issue.type"),
            ("Offer for sale shares", "issue.ofs_shares"),
            ("Face value", "issue.face_value"),
            ("Bid opens", "issue.bid_open_date"),
            ("Bid closes", "issue.bid_close_date"),
            ("Lead managers", "issuer.brlm"),
        ),
    ),
    ("promoter_background", (("Promoters", "issuer.promoters"),)),
    (
        "shareholding",
        (
            ("Pre-issue shares", "cap.pre_issue_shares"),
            ("Promoter holding before the offer (percent)", "cap.promoter_pre_pct"),
        ),
    ),
    (
        "peer_comparison",
        (
            ("Peer P/E highest", "valuation.peer_pe_highest"),
            ("Peer P/E lowest", "valuation.peer_pe_lowest"),
            ("Peer P/E average", "valuation.peer_pe_average"),
        ),
    ),
)


def _latest_full_year(
    rows: Sequence[ExtractedCandidate], key: str
) -> ExtractedCandidate | None:
    """Latest full year on the usual year-end; a part-year column labelled full year is skipped."""
    pool = [
        r for r in rows
        if r.field_key == key and r.value_decimal is not None
        and r.period_end is not None and r.period_key.startswith("FULL_YEAR")
    ]  # fmt: skip
    ends = Counter((r.period_end.month, r.period_end.day) for r in pool if r.period_end)
    if not ends:
        return None
    usual = ends.most_common(1)[0][0]
    on_usual = [
        r
        for r in pool
        if r.period_end and (r.period_end.month, r.period_end.day) == usual
    ]
    return max(on_usual, key=lambda r: (r.period_end, -r.page_index0))


def _financials(rows: Sequence[ExtractedCandidate]) -> Claim | None:
    parts = [
        (label, row)
        for label, key in (
            ("Revenue from operations (INR million)", "fin.revenue_from_operations"),
            ("Profit after tax (INR million)", "fin.pat"),
        )
        if (row := _latest_full_year(rows, key)) is not None
    ]
    if not parts:
        return None
    text = "; ".join(
        f"{label}: {row.value_decimal} (PDF page {row.page_index0})"
        for label, row in parts
    )
    return _claim("key_financials", text, parts[0][1])


def _policy_claims(policy: PolicyClaimInput) -> dict[str, Claim]:
    def make(key: str, text: str) -> Claim:
        return Claim(
            key, text, "CALC", FILE_NAME, policy.page_index0, "Not available",
            "policy.AU_IPO_MAINBOARD",
        )  # fmt: skip

    return {
        "policy_guidelines": make("policy_guidelines", policy.guidelines),
        "policy_deviation": make("policy_deviation", policy.deviation),
        "compliance_status": make(
            "compliance_status", f"Brief-stated policy status: {policy.status}."
        ),
    }


# One placeholder, one printed field from the offer document (first FOUND candidate).
_SINGLE_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("profile_cin", "Corporate identity number", "issuer.cin"),
    ("profile_registered_office", "Registered office", "issuer.registered_office"),
    ("issue_open_date", "Bid opens", "issue.bid_open_date"),
    ("issue_close_date", "Bid closes", "issue.bid_close_date"),
    ("issue_face_value", "Face value (INR per share)", "issue.face_value"),
    ("issue_fresh_shares", "Fresh issue shares", "issue.fresh_shares"),
    ("issue_ofs_shares", "Offer for sale shares", "issue.ofs_shares"),
    ("issue_lot_size", "Bid lot (shares)", "issue.lot_size"),
    ("issue_employee_reservation", "Employee reservation (shares)",
     "issue.employee_reservation_shares"),
    ("peer_pe_highest", "Peer P/E highest", "valuation.peer_pe_highest"),
    ("peer_pe_lowest", "Peer P/E lowest", "valuation.peer_pe_lowest"),
    ("peer_pe_average", "Peer P/E average", "valuation.peer_pe_average"),
    ("sh_post_issue_shares", "Post-offer equity shares", "issue.post_offer_shares"),
    ("sh_promoter_pre_pct", "Promoter holding before the offer (percent)",
     "cap.promoter_pre_pct"),
)  # fmt: skip

_LATEST_YEAR_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("kf_pat", "Profit after tax, latest full year (INR million)", "fin.pat"),
    ("kf_pbt", "Profit before tax, latest full year (INR million)", "fin.pbt"),
    (
        "kf_total_equity",
        "Total equity, latest year end (INR million)",
        "bs.total_equity",
    ),
)

# Companion documents (price band advertisement) fill what the RHP prints as a blank.
_COMPANION_FIELDS: tuple[tuple[str, str, str], ...] = (
    ("issue_lot_size", "Bid lot (shares), price band advertisement", "issue.lot_size"),
    (
        "issue_employee_discount",
        "Employee discount (INR per share), price band advertisement",
        "issue.employee_discount_per_share",
    ),
    (
        "post_issue_pe",
        "P/E at the price band cap, as printed in the price band advertisement",
        "val.pe_at_cap_disclosed",
    ),
    (
        "sh_post_issue_shares",
        "Post-offer equity shares, price band advertisement",
        "cap.post_issue_shares",
    ),
)
COMPANION_FILE = "Tonbo public price band advertisement"
_RUPEES_PER_MILLION = Decimal(1_000_000)


def _latest_point(
    rows: Sequence[ExtractedCandidate], key: str
) -> ExtractedCandidate | None:
    pool = [
        r
        for r in rows
        if r.field_key == key and r.value_decimal is not None and r.period_end
    ]
    if not pool:
        return None
    march = [r for r in pool if r.period_end and r.period_end.month == 3]
    return max(march or pool, key=lambda r: (r.period_end, -r.page_index0))


def _latest_year_claims(rows: Sequence[ExtractedCandidate]) -> dict[str, Claim]:
    out: dict[str, Claim] = {}
    for key, label, field in _LATEST_YEAR_FIELDS:
        row = _latest_full_year(rows, field) or _latest_point(rows, field)
        if row is not None:
            text = f"{label}: {row.value_decimal} ({row.period_end}, PDF page {row.page_index0})"
            out[key] = _claim(key, text, row)
    return out


def _companion_claim(
    key: str,
    text: str,
    cand: CompanionCandidate,
    badge: str = BADGE,
    number: Decimal | None = None,
) -> Claim:
    return Claim(
        key, f"{text}; {UNVERIFIED}.", badge, COMPANION_FILE, cand.page_index, "Not available",
        cand.key, numeric_value=number,
    )  # fmt: skip


def _companion_claims(
    companions: Sequence[CompanionCandidate], have: Mapping[str, Claim]
) -> dict[str, Claim]:
    found = {c.key: c for c in companions if c.status == "FOUND" and c.value}
    out: dict[str, Claim] = {}
    for key, label, field in _COMPANION_FIELDS:
        cand = found.get(field)
        if cand is not None and key not in have:
            out[key] = _companion_claim(
                key, f"{label}: {cand.value} (page {cand.page_index})", cand
            )
    cap, shares = found.get("issue.price_band_cap"), found.get("cap.post_issue_shares")
    if (
        cap is not None
        and shares is not None
        and cap.decimal_value
        and shares.decimal_value
    ):
        value = (
            cap.decimal_value * shares.decimal_value / _RUPEES_PER_MILLION
        ).quantize(Decimal("0.01"))
        text = (
            f"Market capitalisation at the price band cap: {value} INR million "
            f"(system calculation: cap {cap.value} x post-offer shares {shares.value})"
        )
        out["market_cap"] = _companion_claim("market_cap", text, cap, "CALC", value)
    return out


def build_claims(
    rows: Sequence[ExtractedCandidate],
    policy: PolicyClaimInput | None = None,
    *,
    companions: Sequence[CompanionCandidate] = (),
    extra: Mapping[str, Claim] | None = None,
) -> dict[str, Claim]:
    claims: dict[str, Claim] = {}
    for key, parts in _TEXT_SECTIONS:
        built = _joined(rows, parts)
        if built is not None:
            claims[key] = _claim(key, built[0], built[1])
    for key, label, field in _SINGLE_FIELDS:
        row = _first(rows, field)
        if row is not None:
            claims[key] = _claim(
                key, f"{label}: {_shown(row)} (PDF page {row.page_index0})", row
            )
    claims.update(_latest_year_claims(rows))
    claims.update(_companion_claims(companions, claims))
    financial = _financials(rows)
    if financial is not None:
        claims["key_financials"] = financial
    if policy is not None:
        claims.update(_policy_claims(policy))
    if extra:
        claims.update(extra)
    return claims


def measure_coverage(template: NoteTemplate, claims: dict[str, Claim]) -> Coverage:
    populated: list[str] = []
    partial: list[str] = []
    unpopulated: dict[str, str] = {}
    for section in template.sections:
        if section.human_fields:
            unpopulated[section.title] = SECTION_REASONS[section.title]
            continue
        keys = _section_keys(section.blocks, section.table)
        have = [k for k in keys if k in claims]
        if keys and len(have) == len(keys):
            populated.append(section.title)
            continue
        if have:
            partial.append(section.title)
        missing = sorted(k for k in keys if k not in claims)
        reason = SECTION_REASONS[section.title]
        unpopulated[section.title] = (
            f"{reason} Missing inputs: {', '.join(missing)}." if missing else reason
        )
    owned = tuple(t for t in unpopulated if t in REVIEWER_OWNED)
    return Coverage(
        len(template.sections), tuple(populated), tuple(partial), unpopulated, owned
    )


def _section_keys(
    blocks: tuple[str, ...], table: tuple[tuple[str, str], ...]
) -> set[str]:
    from app.outputs.note import PLACEHOLDER

    return set(PLACEHOLDER.findall(" ".join(blocks))) | {key for _, key in table}
