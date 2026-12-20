"""Claims and coverage for the real-document note sample.

Every claim is built from a cited candidate the reader found. A value that is not printed, or is
printed as a blank, gives no claim. Coverage is reported two ways: strict (every input of a
section is a cited claim) and with stated reasons (strict, plus sections only a person may fill).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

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
    "Credit Rating": "Needs the rating rationale document, which is not loaded for this deal.",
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
    "Anchor Assessment": "No anchor allocation document is loaded for this deal.",
    "Compliance Status": "Needs the brief-stated policy status.",
    "Valuation and Peer Comparison": (
        "Market capitalisation and post-issue P/E need a printed price; the price band is blank."
    ),
    "Other Directors": "The reader has no candidate for the list of directors.",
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
    return next((r for r in rows if r.field_key.split("[", 1)[0] == key and _usable(r)), None)


def _usable(row: ExtractedCandidate) -> bool:
    return row.status == "FOUND" and (bool(row.value_text) or row.value_decimal is not None)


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
    found = [(label, row) for label, key in parts if (row := _first(rows, key)) is not None]
    if not found:
        return None
    text = "; ".join(f"{label}: {_shown(row)} (PDF page {row.page_index0})" for label, row in found)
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


def _latest_full_year(rows: Sequence[ExtractedCandidate], key: str) -> ExtractedCandidate | None:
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
    on_usual = [r for r in pool if r.period_end and (r.period_end.month, r.period_end.day) == usual]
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
        f"{label}: {row.value_decimal} (PDF page {row.page_index0})" for label, row in parts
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


def build_claims(
    rows: Sequence[ExtractedCandidate], policy: PolicyClaimInput | None = None
) -> dict[str, Claim]:
    claims: dict[str, Claim] = {}
    for key, parts in _TEXT_SECTIONS:
        built = _joined(rows, parts)
        if built is not None:
            claims[key] = _claim(key, built[0], built[1])
    financial = _financials(rows)
    if financial is not None:
        claims["key_financials"] = financial
    if policy is not None:
        claims.update(_policy_claims(policy))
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
        unpopulated[section.title] = SECTION_REASONS[section.title]
    owned = tuple(t for t in unpopulated if t in REVIEWER_OWNED)
    return Coverage(len(template.sections), tuple(populated), tuple(partial), unpopulated, owned)


def _section_keys(blocks: tuple[str, ...], table: tuple[tuple[str, str], ...]) -> set[str]:
    from app.outputs.note import PLACEHOLDER

    return set(PLACEHOLDER.findall(" ".join(blocks))) | {key for _, key in table}
