"""The IC note's sections, in the order and with the titles of the board's note template.

Each section is filled from accepted facts, system calculations, the policy run, or (for the
business narrative only) checked AI wording. A section with nothing to show says why in one
short line. The recommendation and sign-off fields are always blank for a person.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
from functools import partial
from typing import Any

from app.outputs.ic_note import (
    DASH,
    NOT_DISCLOSED,
    AiDraft,
    Block,
    FactRecord,
    Facts,
    IcNote,
    IcSection,
    PolicyInputs,
    crore,
    indian,
    long_date,
    percent,
    period_label,
    ratio,
    rupee,
    rupees_crore,
    times,
)

TEMPLATE_TITLES = (
    "Executive Summary",
    "Company and Industry Profile",
    "Issue Details",
    "Credit Rating",
    "Promoter Background",
    "Limits Table",
    "Current Exposure Summary",
    "Proposal",
    "Policy Guidelines",
    "Regulatory Limits",
    "Financial Analysis",
    "Business Overview",
    "Key Business Strategies",
    "Strengths",
    "Risks",
    "Anchor Assessment",
    "Compliance Status",
    "Valuation and Peer Comparison",
    "Other Directors",
    "Key Financial Numbers",
    "Shareholding",
    "Proposed By and Checked By",
    "Recommendation Fields",
)
HEADER_TITLE = "Header Block"  # shown as the memo table at the top, not as a heading
AI_TITLES = frozenset({"Business Overview", "Key Business Strategies", "Strengths", "Risks"})
POLICY_TITLES = frozenset(
    {
        "Limits Table",
        "Current Exposure Summary",
        "Proposal",
        "Policy Guidelines",
        "Regulatory Limits",
    }
)
REVIEWER_LINE = "To be written by the reviewer."
POLICY_PENDING = "Shown after the policy checks are run under Numbers and checks."
FIGURES_PENDING = (
    "The bank's own figures (current exposure and the proposed amount) have not been entered. "
    "A person enters them under Numbers and checks, Bank figures."
)
_FIGURE_TITLES = frozenset({"Current Exposure Summary", "Proposal"})
MISSING_LINE = "Not available in the documents read so far."
DECISION_CAPTION = "The system leaves these fields blank; a person fills them."


def _kv(rows: Sequence[tuple[str, str | None]], caption: str = "") -> Block:
    shown = tuple((label, value) for label, value in rows if value and value != DASH)
    return Block("kv", rows=shown, caption=caption)


def _first_sentence(text: str, limit: int = 420) -> str:
    cut = text.split(". ")[0].strip()
    if "[" in cut:  # an unfilled amount such as "aggregating to ₹[●] million"
        cut = re.split(r"\s+(?:aggregating|amounting)\b|\s*\[", cut)[0].rstrip(" ,")
    cut = cut if cut.endswith(".") else cut + "."
    return cut if len(cut) <= limit else cut[: limit - 1].rstrip() + "…"


def _shares(value: Decimal | None) -> str | None:
    return indian(value) if value else None


def _blank(facts: Facts, *keys: str) -> str | None:
    return NOT_DISCLOSED if facts.undisclosed(*keys) else None


# ---------------------------------------------------------------- the offer


class _Offer:
    """The offer terms read once and shared by several sections."""

    def __init__(self, facts: Facts) -> None:
        self.floor = facts.num("issue.price_band_floor", "Price band (lower)")
        self.cap = facts.num("issue.price_band_cap", "Price band (upper)")
        self.lot = facts.num("issue.lot_size", "Bid lot")
        self.ofs_shares = facts.num("issue.ofs_shares", "Offer for sale (shares)")
        self.fresh = facts.num("issue.fresh_issue_amount", "Fresh issue")
        self.shares_after = facts.num("issue.post_offer_shares", "Shares after the offer")
        gross = facts.num("issue.total_size_gross", "Offer size")
        ofs_amount = facts.num("issue.ofs_amount", "Offer for sale (amount)")
        self.size_calculated = False
        if gross is None and ofs_amount is not None and not self.fresh:
            gross = ofs_amount
        if gross is None and self.ofs_shares and self.cap and not self.fresh:
            gross = self.ofs_shares * self.cap
            self.size_calculated = True
        self.gross = gross

    def band(self, facts: Facts) -> str | None:
        if self.floor and self.cap:
            return f"{rupee(self.floor)} to {rupee(self.cap)} per share"
        keys = (
            "issue.price_band_cap",
            "issue.price_band_floor",
            "issue.price_cap",
            "issue.price_floor",
        )
        return NOT_DISCLOSED if facts.undisclosed(*keys) else None


def _issue_details(facts: Facts, offer: _Offer) -> tuple[Block, ...]:
    split = [
        facts.num(k, label)
        for k, label in (
            ("issue.qib_pct", "QIB share"),
            ("issue.nii_pct", "NII share"),
            ("issue.retail_pct", "Retail share"),
        )
    ]
    dates = [
        facts.text(k, label)
        for k, label in (
            ("issue.anchor_bidding_date", "Anchor bidding date"),
            ("issue.bid_open_date", "Bid opening date"),
            ("issue.bid_close_date", "Bid closing date"),
        )
    ]
    discount = facts.num("issue.employee_discount_per_share", "Employee discount")
    employees = facts.num("issue.employee_reservation_shares", "Employee reservation")
    rows = [
        ("Issue type", facts.text("issue.type", "Issue type")),
        (
            "Structure",
            (
                "Offer for sale only; the company receives no proceeds"
                if offer.fresh == 0 and offer.ofs_shares
                else None
            ),
        ),
        ("Price band", offer.band(facts)),
        ("Face value", rupee(facts.num("issue.face_value", "Face value"))),
        (
            "Offer size (upper band)",
            (
                rupees_crore(offer.gross)
                if offer.gross
                else _blank(facts, "issue.total_size_gross", "issue.ofs_amount", "issue.ofs_value")
            ),
        ),
        ("Offer for sale", f"{indian(offer.ofs_shares)} shares" if offer.ofs_shares else None),
        (
            "Employee reservation",
            (
                (
                    f"{indian(employees)} shares"
                    + (f", discount {rupee(discount)} per share" if discount else "")
                )
                if employees
                else None
            ),
        ),
        ("Offer expenses", _blank(facts, "issue.offer_expenses")),
        (
            "Minimum bid",
            (
                f"{indian(offer.lot)} shares ({rupee(offer.lot * offer.cap)} at the upper band)"
                if offer.lot and offer.cap
                else None
            ),
        ),
        (
            "Allocation",
            (
                f"QIB {indian(split[0])}% · NII {indian(split[1])}% · Retail {indian(split[2])}%"
                if split[0] is not None and split[1] is not None and split[2] is not None
                else None
            ),
        ),
        ("Anchor bidding", long_date(dates[0]) if dates[0] else None),
        (
            "Bid period",
            f"{long_date(dates[1])} to {long_date(dates[2])}" if all(dates[1:]) else None,
        ),
        ("Listing", facts.text("issuer.listing_exchanges", "Listing")),
        ("Registrar", facts.text("issuer.registrar", "Registrar")),
    ]
    caption = (
        "Offer size is calculated as the offer-for-sale shares times the upper band."
        if offer.size_calculated
        else ""
    )
    blocks = [_kv(rows, caption)]
    purpose = facts.text("objects.purpose", "Objects of the offer")
    if purpose:
        blocks.append(Block("para", text=f"Objects of the offer: {_first_sentence(purpose)}"))
    return tuple(blocks)


def _profile(facts: Facts) -> tuple[Block, ...]:
    return (
        _kv(
            [
                ("Company", facts.text("issuer.legal_name", "Company")),
                ("Industry", facts.text("issuer.industry", "Industry")),
                ("CIN", facts.text("issuer.cin", "CIN")),
                ("Registered office", facts.text("issuer.registered_office", "Registered office")),
                ("Statutory auditor", facts.text("issuer.statutory_auditor", "Statutory auditor")),
                ("Board", _board(facts.text("issuer.board", "Board"))),
            ]
        ),
    )


def _rating(facts: Facts) -> str | None:
    grade = facts.text("rating.grade", "Credit rating")
    if not grade:
        return None
    agency = facts.text("rating.agency", "Rating agency") or ""
    outlook = facts.text("rating.outlook", "Rating outlook")
    when = facts.text("rating.date", "Rating date")
    parts = [f"{agency} {grade}".strip()]
    if outlook:
        parts.append(f"outlook {outlook}")
    if when:
        parts.append(long_date(when))
    return ", ".join(parts)


def _promoters(facts: Facts) -> tuple[Block, ...]:
    return (
        _kv(
            [
                ("Promoters", facts.text("issuer.promoters", "Promoters")),
                (
                    "Promoter holding before the offer",
                    percent(facts.num("cap.promoter_pre_pct", "Promoter holding")),
                ),
            ]
        ),
    )


def _shareholding(facts: Facts, offer: _Offer) -> tuple[Block, ...]:
    return (
        _kv(
            [
                (
                    "Shares before the offer",
                    _shares(facts.num("issue.pre_offer_shares", "Shares before the offer")),
                ),
                ("Shares after the offer", _shares(offer.shares_after)),
                (
                    "Promoter holding before the offer",
                    percent(facts.num("cap.promoter_pre_pct", "Promoter holding")),
                ),
            ]
        ),
    )


# ---------------------------------------------------------------- financials


_FIN_ROWS = (
    ("Revenue from operations", "fin.revenue_from_operations", "crore"),
    ("Total income", "fin.total_income", "crore"),
    ("EBITDA", "fin.ebitda_disclosed", "crore"),
    ("Profit before tax", "fin.pbt", "crore"),
    ("Profit after tax", "fin.pat", "crore"),
    ("Diluted EPS (₹)", "fin.eps_diluted", "rs"),
)


def _financials(facts: Facts) -> tuple[Block, ...]:
    periods = facts.periods()
    if not periods:
        return ()
    header = ("₹ crore", *(period_label(pk) for pk in periods))
    rows: list[tuple[str, ...]] = []
    values: dict[str, list[Decimal | None]] = {}
    for label, key, kind in _FIN_ROWS:
        series = [facts.at(key, pk, label) for pk in periods]
        values[key] = series
        if any(v is not None for v in series):
            rows.append(
                (
                    label,
                    *(
                        crore(v) if kind == "crore" else (DASH if v is None else indian(v, 2))
                        for v in series
                    ),
                )
            )
    worth = [
        facts.at("fin.net_worth", "POINT:" + pk.split(":", 1)[1], "Net worth") for pk in periods
    ]
    if any(v is not None for v in worth):
        rows.append(("Net worth (period end)", *(crore(v) for v in worth)))
    revenue = values.get("fin.revenue_from_operations", [])
    for label, key in (("EBITDA margin", "fin.ebitda_disclosed"), ("PAT margin", "fin.pat")):
        margins = [
            ratio(top, bottom, 100)
            for top, bottom in zip(values.get(key, []), revenue, strict=False)
        ]
        if any(m is not None for m in margins):
            rows.append((label, *(percent(m) for m in margins)))
    notes = ["Restated consolidated figures from the offer document; margins are calculated."]
    stubs = [pk for pk in periods if pk.startswith("STUB:")]
    if stubs:
        stub_end = long_date(stubs[0].split(":", 1)[1])
        notes.append(f"{period_label(stubs[0])} is the period to {stub_end}, not annualised.")
    if any(v is None for series in values.values() for v in series if series):
        notes.append("A dash means the figure is not yet accepted in the evidence review.")
    return (Block("table", header=header, rows=tuple(rows), caption=" ".join(notes)),)


def _latest_year(facts: Facts) -> str:
    return next((pk for pk in facts.periods() if pk.startswith("FULL_YEAR:")), "")


def _key_numbers(facts: Facts) -> tuple[Block, ...]:
    year = _latest_year(facts)
    if not year:
        return ()
    label = period_label(year)
    end = year.split(":", 1)[1]
    return (
        _kv(
            [
                (
                    f"Revenue from operations, {label}",
                    rupees_crore(
                        facts.at("fin.revenue_from_operations", year, "Revenue from operations")
                    ),
                ),
                (
                    f"EBITDA, {label}",
                    rupees_crore(facts.at("fin.ebitda_disclosed", year, "EBITDA")),
                ),
                (
                    f"Profit before tax, {label}",
                    rupees_crore(facts.at("fin.pbt", year, "Profit before tax")),
                ),
                (
                    f"Profit after tax, {label}",
                    rupees_crore(facts.at("fin.pat", year, "Profit after tax")),
                ),
                (
                    f"Net worth, {long_date(end)}",
                    rupees_crore(facts.at("fin.net_worth", f"POINT:{end}", "Net worth")),
                ),
            ]
        ),
    )


# ---------------------------------------------------------------- valuation and anchor


def _valuation(facts: Facts, offer: _Offer, metrics: Mapping[str, Decimal]) -> tuple[Block, ...]:
    year = _latest_year(facts)
    eps = facts.at("fin.eps_diluted", year, "Diluted EPS") if year else None
    cap_mcap = metrics.get("market_cap") or (
        offer.shares_after * offer.cap if offer.shares_after and offer.cap else None
    )
    floor_mcap = offer.shares_after * offer.floor if offer.shares_after and offer.floor else None
    cap_pe = metrics.get("pe_ratio") or ratio(offer.cap, eps)
    floor_pe = ratio(offer.floor, eps) if eps and eps > 0 else None
    worth_key = max((pk for (k, pk) in facts.periodic if k == "fin.net_worth"), default="")
    worth = facts.at("fin.net_worth", worth_key, "Net worth") if worth_key else None
    blocks: list[Block] = []
    if cap_mcap or floor_mcap:
        blocks.append(
            Block(
                "table",
                header=("", f"Lower band {rupee(offer.floor)}", f"Upper band {rupee(offer.cap)}"),
                rows=(
                    ("Market capitalisation (₹ crore)", crore(floor_mcap), crore(cap_mcap)),
                    (
                        f"P/E on {period_label(year) if year else 'latest'} diluted EPS",
                        times(floor_pe),
                        times(cap_pe),
                    ),
                    (
                        "Price to book (latest net worth)",
                        times(ratio(floor_mcap, worth)),
                        times(ratio(cap_mcap, worth)),
                    ),
                ),
                caption="Calculated by the system from accepted facts; shares are post-offer.",
            )
        )
    peers = [
        facts.num(k, label)
        for k, label in (
            ("valuation.peer_pe_lowest", "Peer P/E (lowest)"),
            ("valuation.peer_pe_average", "Peer P/E (average)"),
            ("valuation.peer_pe_highest", "Peer P/E (highest)"),
        )
    ]
    blocks.append(
        _kv(
            [
                (
                    "Listed peer P/E (lowest / average / highest)",
                    " / ".join(times(p) for p in peers) if any(peers) else None,
                ),
                (
                    "Weighted average RoNW",
                    percent(facts.num("valuation.ronw_weighted_avg", "RoNW")),
                ),
            ]
        )
    )
    return tuple(blocks)


def _anchor(facts: Facts) -> tuple[Block, ...]:
    amount = facts.num("anchor.total_amount", "Anchor amount")
    if amount is None:
        return ()
    funds = facts.num("anchor.mf_count", "Mutual funds")
    schemes = facts.num("anchor.mf_scheme_count", "Mutual fund schemes")
    blocks = [
        _kv(
            [
                ("Amount raised", rupees_crore(amount)),
                ("Shares allotted", _shares(facts.num("anchor.total_shares", "Anchor shares"))),
                ("Price", rupee(facts.num("anchor.price", "Anchor price"))),
                (
                    "Allotment date",
                    long_date(facts.text("anchor.allotment_date", "Anchor allotment")),
                ),
                ("Investors", _shares(facts.num("anchor.num_investors", "Anchor investors"))),
                (
                    "Mutual funds",
                    (
                        f"{indian(funds)} funds through {indian(schemes)} schemes"
                        if funds and schemes
                        else None
                    ),
                ),
                ("Mutual fund share", percent(facts.num("anchor.mf_pct", "Mutual fund share"))),
                ("Insurer share", percent(facts.num("anchor.insurer_pct", "Insurer share"))),
                ("Top 5 investors' share", percent(facts.num("anchor.top5_pct", "Top 5 share"))),
                ("Top 10 investors' share", percent(facts.num("anchor.top10_pct", "Top 10 share"))),
            ]
        )
    ]
    names = _top_anchor_names(facts.text("anchor.investors", "Anchor investors list"))
    if names:
        blocks.append(Block("para", text="Largest anchor investors: " + "; ".join(names) + "."))
    return tuple(blocks)


def _top_anchor_names(raw: str | None, count: int = 5) -> list[str]:
    try:
        items = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    scored: list[tuple[Decimal, str]] = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        try:
            weight = Decimal(str(item.get("shares") or item.get("amount") or 0))
        except InvalidOperation:
            weight = Decimal(0)
        scored.append((weight, " ".join(str(item["name"]).split())))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    names: list[str] = []
    for _, name in scored:
        if name not in names:
            names.append(name)
    return names[:count]


# ---------------------------------------------------------------- summary, policy, AI


def _executive_summary(facts: Facts, offer: _Offer, metrics: Mapping[str, Decimal]) -> Block:
    company = facts.text("issuer.legal_name", "Company") or "The company"
    industry = facts.text("issuer.industry", "Industry")
    lines = [f"{company}{f' ({industry})' if industry else ''} is coming to market"]
    if offer.ofs_shares and offer.fresh == 0:
        lines[0] += f" with an offer for sale of {indian(offer.ofs_shares)} shares"
    band = offer.band(facts)
    if band and band != NOT_DISCLOSED:
        lines[0] += f" at a price band of {band}"
    if offer.gross:
        lines[0] += f", about {rupees_crore(offer.gross)} at the upper band"
    lines[0] += "."
    mcap, pe, year = metrics.get("market_cap"), metrics.get("pe_ratio"), _latest_year(facts)
    if mcap and pe and year:
        lines.append(
            f"At the upper band the market capitalisation is {rupees_crore(mcap)} and "
            f"the P/E is {times(pe)} on {period_label(year)} diluted EPS."
        )
    if year:
        revenue = facts.at("fin.revenue_from_operations", year, "Revenue from operations")
        pat = facts.at("fin.pat", year, "Profit after tax")
        if revenue:
            tail = f" and profit after tax {rupees_crore(pat)}" if pat else ""
            lines.append(
                f"{period_label(year)} revenue from operations was {rupees_crore(revenue)}{tail}."
            )
    amount = facts.num("anchor.total_amount", "Anchor amount")
    investors = facts.num("anchor.num_investors", "Anchor investors")
    if amount and investors:
        lines.append(
            f"The anchor book raised {rupees_crore(amount)} from {indian(investors)} investors."
        )
    rating = _rating(facts)
    if rating:
        lines.append(f"Credit rating: {rating}.")
    return Block("para", text=" ".join(lines))


def _board(raw: str | None) -> str | None:
    if raw is None:
        return None
    return {"MAINBOARD": "Main board", "SME": "SME platform"}.get(raw.strip().upper(), raw)


def _policy_table(rows: Sequence[tuple[str, ...]], heading: str) -> tuple[Block, ...]:
    if not rows:
        return ()
    header = (heading, "Result", "Basis")[: max(len(r) for r in rows)]
    return (Block("table", header=header, rows=tuple(rows)),)


def _compliance(policy: PolicyInputs) -> tuple[Block, ...]:
    if policy.summary:
        return (Block("para", text=policy.summary),)
    ran = any((policy.guidelines, policy.limits, policy.regulatory))
    text = (
        "See the policy, limit and regulatory rows above."
        if ran
        else "The policy checks have not been run for this deal yet. Run them under Numbers and "
        "checks, then build the outputs again."
    )
    return (Block("para", text=text),)


def _ai(draft: AiDraft | None, title: str) -> tuple[Block, ...]:
    if draft is None:
        return ()
    if title == "Business Overview":
        return (Block("para", text=draft.overview),) if draft.overview else ()
    items = {
        "Key Business Strategies": draft.strategies,
        "Strengths": draft.strengths,
        "Risks": draft.risks,
    }.get(title, ())
    return (Block("bullets", items=items),) if items else ()


def _blank_fields(labels: Sequence[str]) -> tuple[Block, ...]:
    return (Block("kv", rows=tuple((label, "") for label in labels), caption=DECISION_CAPTION),)


def _content(
    facts: Facts, metrics: Mapping[str, Decimal], policy: PolicyInputs, draft: AiDraft | None
) -> dict[str, Callable[[], tuple[Block, ...]]]:
    offer = _Offer(facts)
    return {
        "Executive Summary": lambda: (_executive_summary(facts, offer, metrics),),
        "Company and Industry Profile": lambda: _profile(facts),
        "Issue Details": lambda: _issue_details(facts, offer),
        "Credit Rating": lambda: (_kv([("Rating", _rating(facts))]),),
        "Promoter Background": lambda: _promoters(facts),
        "Limits Table": lambda: _policy_table(policy.limits, "Limit"),
        "Current Exposure Summary": lambda: _policy_table(policy.exposure, "Exposure"),
        "Proposal": lambda: _policy_table(policy.proposal, "Proposal"),
        "Policy Guidelines": lambda: _policy_table(policy.guidelines, "Guideline"),
        "Regulatory Limits": lambda: _policy_table(policy.regulatory, "Regulatory test"),
        "Financial Analysis": lambda: _financials(facts),
        "Anchor Assessment": lambda: _anchor(facts),
        "Compliance Status": lambda: _compliance(policy),
        "Valuation and Peer Comparison": lambda: _valuation(facts, offer, metrics),
        "Key Financial Numbers": lambda: _key_numbers(facts),
        "Shareholding": lambda: _shareholding(facts, offer),
        "Proposed By and Checked By": lambda: _blank_fields(("Proposed by", "Checked by")),
        "Recommendation Fields": lambda: _blank_fields(
            ("Recommendation", "Amount and price", "Conditions", "Approved by")
        ),
        **{title: partial(_ai, draft, title) for title in AI_TITLES},
    }


def _fallback(title: str) -> str:
    if title in AI_TITLES:
        return REVIEWER_LINE
    if title in _FIGURE_TITLES:
        return FIGURES_PENDING
    if title in POLICY_TITLES:
        return POLICY_PENDING
    if title == "Other Directors":
        return REVIEWER_LINE
    return MISSING_LINE


def _non_empty(blocks: tuple[Block, ...]) -> tuple[Block, ...]:
    return tuple(b for b in blocks if b.rows or b.items or (b.kind == "para" and b.text))


_GATE_WORDS = {
    "MANDATORY_FIELDS": "required facts are missing",
    "CONFLICTS": "conflicts are open",
    "RULES_RUN": "policy checks have not been run",
    "POLICY_APPROVED": "the policy pack is not approved",
    "CLAIMS_CITED": "some statements have no source",
    "MAKER_CHECKER": "maker and checker sign-off is pending",
}


def plain_banner(raw: str) -> str:
    """The readiness watermark in plain words, without the internal gate codes."""
    text = raw.strip()
    if not text:
        return ""
    reasons = [words for code, words in _GATE_WORDS.items() if code in text]
    if not reasons:
        return text.removeprefix("DRAFT:").strip()
    return "not final: " + "; ".join(reasons) + "."


def build_ic_note(
    records: Sequence[FactRecord],
    *,
    metrics: Mapping[str, Any],
    policy: PolicyInputs,
    banner: str = "",
    ai_draft: AiDraft | None = None,
    titles: Sequence[str] = TEMPLATE_TITLES,
    prepared_on: date | None = None,
    state_hash: str = "",
) -> IcNote:
    facts = Facts(records)
    numbers = {k: v for k, v in metrics.items() if isinstance(v, Decimal)}
    content = _content(facts, numbers, policy, ai_draft)
    sections: list[IcSection] = []
    for title in titles:
        if title == HEADER_TITLE:
            continue
        builder = content.get(title)
        blocks = _non_empty(builder()) if builder is not None else ()
        is_ai = title in AI_TITLES and bool(blocks)
        if not blocks:
            blocks = (Block("para", text=_fallback(title)),)
        sections.append(IcSection(title, blocks, ai_draft=is_ai))
    company = facts.text("issuer.legal_name", "Company") or "the issuer"
    memo = (
        ("Date", long_date((prepared_on or date.today()).isoformat())),
        ("To", "Investment Committee"),
        ("From", "IPO appraisal desk"),
        ("Subject", f"Initial public offer of {company}"),
    )
    return IcNote(
        title="Investment Committee Note",
        memo=memo,
        banner=plain_banner(banner),
        sections=tuple(sections),
        sources=facts.sources(),
        state_hash=state_hash,
    )
