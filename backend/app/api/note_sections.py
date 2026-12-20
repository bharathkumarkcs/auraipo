"""IC note section lines built from accepted facts.

Each line shows one accepted fact under a plain label and cites that fact's own page, so every
figure in the note keeps its source. Figures are taken for the same period the calculations use
(the latest full year in the usual year-end month); a quarter is never used for a year line.
Nothing here writes judgement: strengths, risks, the proposal and the decision stay with people.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass

from app.api.routes_calculations import _pick_fact, default_calc_period
from app.outputs.note import Claim
from app.workflow.deal_access import AcceptedFactRecord


@dataclass(frozen=True)
class SectionLine:
    key: str
    label: str
    fields: tuple[str, ...]


SECTION_LINES: tuple[SectionLine, ...] = (
    SectionLine("issuer_name", "Issuer", ("issuer.legal_name",)),
    SectionLine("company_profile", "Issuer", ("issuer.legal_name",)),
    SectionLine("profile_registered_office", "Registered office", ("issuer.registered_office",)),
    SectionLine("profile_cin", "Corporate identity number", ("issuer.cin",)),
    SectionLine(
        "promoter_background",
        "Promoters named in the offer document",
        ("issuer.promoters",),
    ),
    SectionLine("key_financials", "Revenue from operations", ("fin.revenue_from_operations",)),
    SectionLine("kf_pbt", "Profit before tax", ("fin.pbt",)),
    SectionLine("kf_pat", "Profit after tax", ("fin.pat",)),
    SectionLine("kf_total_equity", "Total equity", ("bs.total_equity",)),
    SectionLine(
        "shareholding",
        "Shares before the offer",
        ("issue.pre_offer_shares", "cap.pre_issue_shares"),
    ),
    SectionLine(
        "sh_promoter_pre_pct",
        "Promoter holding before the offer",
        ("cap.promoter_pre_pct",),
    ),
    SectionLine(
        "sh_post_issue_shares",
        "Shares after the offer",
        ("cap.post_issue_shares", "issue.post_offer_shares"),
    ),
    SectionLine(
        "peer_pe_highest",
        "Highest peer P/E in the offer document",
        ("valuation.peer_pe_highest",),
    ),
    SectionLine(
        "peer_pe_lowest",
        "Lowest peer P/E in the offer document",
        ("valuation.peer_pe_lowest",),
    ),
    SectionLine(
        "peer_pe_average",
        "Average peer P/E in the offer document",
        ("valuation.peer_pe_average",),
    ),
    SectionLine(
        "anchor_assessment",
        "Largest anchor share of the QIB portion",
        ("issue.anchor_max_share_of_qib",),
    ),
    SectionLine("anchor_bid_date", "Anchor bidding date", ("issue.anchor_bid_date",)),
    SectionLine(
        "anchor_top5",
        "Anchor book share of the largest investors, narrow group",
        ("anchor.top5_pct",),
    ),
    SectionLine(
        "anchor_top10",
        "Anchor book share of the largest investors, wide group",
        ("anchor.top10_pct",),
    ),
    SectionLine("anchor_mf_share", "Mutual funds, share of the anchor book", ("anchor.mf_pct",)),
    SectionLine(
        "anchor_insurer_share",
        "Insurers, share of the anchor book",
        ("anchor.insurer_pct",),
    ),
    SectionLine("issue_open_date", "Issue opens", ("issue.open_date",)),
    SectionLine("issue_close_date", "Issue closes", ("issue.close_date",)),
    SectionLine("issue_lot_size", "Lot size, shares", ("issue.lot_size",)),
    SectionLine("issue_face_value", "Face value per share", ("issue.face_value",)),
    SectionLine("issue_ofs_shares", "Shares in the offer for sale", ("issue.ofs_shares",)),
    SectionLine("issue_fresh_shares", "Shares in the fresh issue", ("issue.fresh_shares",)),
    SectionLine(
        "issue_employee_reservation",
        "Shares reserved for employees",
        ("issue.employee_reservation_shares",),
    ),
    SectionLine(
        "issue_employee_discount",
        "Employee discount per share",
        ("issue.employee_discount_per_share",),
    ),
    SectionLine("rating_agency", "Grading agency", ("rating.agency",)),
    SectionLine("rating_grade", "Credit grade", ("rating.grade",)),
    SectionLine("rating_outlook", "Grade outlook", ("rating.outlook",)),
    SectionLine("rating_date", "Grade date", ("rating.date",)),
)


def _source_key(rec: AcceptedFactRecord) -> str:
    if rec.period_key and rec.period_key != "STATIC":
        return f"{rec.field_key}__{rec.period_key}"
    return rec.field_key


def _pick(
    usable: list[AcceptedFactRecord], fields: tuple[str, ...], period: str
) -> AcceptedFactRecord | None:
    """A figure for the calculation period, else the newest accepted text for the line."""
    rec = _pick_fact(usable, fields, period)
    if rec is not None:
        return rec
    for key in fields:
        texts = [r for r in usable if r.field_key == key and r.value_text and r.value_text.strip()]
        if texts:
            return texts[-1]
    return None


def _line_text(line: SectionLine, rec: AcceptedFactRecord, base: Claim) -> str:
    if rec.value_decimal is not None and "{value}" in base.text:
        unit = base.text.rsplit("{value}", 1)[1].strip().rstrip(".").strip()
        return f"{line.label}: {{value}} {unit}." if unit else f"{line.label}: {{value}}."
    prefix = f"{rec.field_key}:"
    if base.text.startswith(prefix):
        return f"{line.label}:{base.text[len(prefix):]}"
    return f"{line.label}: {base.text}"


def section_claims(
    accepted: list[AcceptedFactRecord],
    fact_claims: dict[str, Claim],
    fact_block_ids: dict[str, str],
) -> tuple[dict[str, Claim], dict[str, str]]:
    """One claim per section line that has an accepted fact; with the fact's evidence block id."""
    usable = [rec for rec in accepted if rec.state == "ACCEPTED"]
    period = default_calc_period(usable) or "STATIC"
    claims: dict[str, Claim] = {}
    block_ids: dict[str, str] = {}
    for line in SECTION_LINES:
        rec = _pick(usable, line.fields, period)
        if rec is None:
            continue
        skey = _source_key(rec)
        base = fact_claims.get(skey)
        if base is None:
            continue
        claims[line.key] = dataclasses.replace(base, key=line.key, text=_line_text(line, rec, base))
        if skey in fact_block_ids:
            block_ids[line.key] = fact_block_ids[skey]
    return claims, block_ids
