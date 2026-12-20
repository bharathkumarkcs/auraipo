"""Build fields/field_dictionary.yaml from Spec Annex A. Adds no field and no synonym of its own.

Tables A.1 to A.4 and A.7 are parsed. The prose sections A.5, A.6 and A.8 to A.11 are listed in
PROSE below exactly as the Spec states them; a value the Spec does not state is None.
Run: python eval/extract/build_field_dictionary.py
"""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "docs" / "specification" / "AURA_IPO_Requirements_Specification.md"
OUT = ROOT / "fields" / "field_dictionary.yaml"
KEY = re.compile(r"[a-z]+\.[a-z0-9_]+")
QUOTED = re.compile(r'"([^"]+)"')
SYNONYM_HEADERS = {"Synonyms / notes", "Synonyms", "Notes"}

# (key, type, critical, section, note): only what the Spec states for A.5, A.6 and A.8 to A.11.
S_FIN = "Summary Financial Information or Basis for Issue Price"
PROSE: dict[str, list[tuple[str, str | None, bool | None, str | None, str]]] = {
    "A.5": [
        (
            k,
            "N",
            False,
            S_FIN,
            "ratio as disclosed; a difference from our calculation is a DEFINITION exception",
        )
        for k in (
            "ratio.roe_disclosed",
            "ratio.ronw_disclosed",
            "ratio.roce_disclosed",
            "ratio.debt_equity_disclosed",
            "ratio.nav_per_share_disclosed",
            "ratio.ebitda_margin_disclosed",
            "ratio.pat_margin_disclosed",
            "ratio.current_ratio_disclosed",
        )
    ],
    "A.6": [
        ("val.pe_at_floor_disclosed", "N", False, "Basis for Issue Price", ""),
        ("val.pe_at_cap_disclosed", "N", False, "Basis for Issue Price", ""),
        ("val.pb_disclosed", "N", False, "Basis for Issue Price", ""),
        ("val.peers", "L", False, None, "list of name, pe, pb, roe, revenue"),
        ("val.basis_text", "T", False, None, ""),
    ],
    "A.8": [
        ("obj.items", "L", True, None, "list of purpose, amount, pct"),
        ("obj.debt_repayment_amount", "M", False, None, ""),
        ("obj.capex_amount", "M", False, None, ""),
        ("obj.general_corporate_purposes_amount", "M", False, None, ""),
        ("obj.issue_expenses_total", "M", False, None, ""),
        (
            "obj.total_fresh_utilisation",
            "M",
            True,
            None,
            "must equal issue.fresh_issue_amount less issue expenses within rounding",
        ),
    ],
    "A.9": [
        ("lit.total_cases_count", None, True, None, ""),
        ("lit.criminal_count", None, False, None, ""),
        ("lit.civil_material_count", None, False, None, ""),
        ("lit.tax_disputes_amount", None, False, None, ""),
        ("lit.regulatory_actions_count", None, False, None, ""),
        ("lit.promoter_litigation_count", None, False, None, ""),
        ("risk.customer_concentration_pct", None, False, None, ""),
        ("risk.supplier_concentration_pct", None, False, None, ""),
        ("risk.related_party_txn_amount", None, False, None, ""),
        ("risk.top_factors", "L", False, None, "list of cited claims, max 10"),
        ("risk.auditor_qualifications", "L", False, None, "list of cited claims"),
    ],
    "A.10": [
        (
            "anchor.investors",
            "L",
            True,
            None,
            "list of name, category, shares, price, amount",
        ),
        ("anchor.total_shares", None, True, None, ""),
        ("anchor.total_amount", None, True, None, ""),
        ("anchor.price", None, True, None, ""),
        (
            "anchor.num_applications",
            None,
            False,
            None,
            "applications and investors are separate (OQ-07)",
        ),
        (
            "anchor.num_investors",
            None,
            False,
            None,
            "applications and investors are separate (OQ-07)",
        ),
        ("anchor.allotment_date", None, True, None, ""),
        ("anchor.lockin_30_shares", None, False, None, ""),
        ("anchor.lockin_90_shares", None, False, None, ""),
    ],
    "A.11": [
        (
            "pol.bank_existing_holding_shares",
            "N",
            None,
            None,
            "INTERNAL or CONFIDENTIAL; SYNTHETIC until OQ-04",
        ),
        (
            "pol.industry_exposure_by_group",
            "L",
            None,
            None,
            "list of industry, group, amount; INTERNAL or CONFIDENTIAL; SYNTHETIC until OQ-04",
        ),
        (
            "pol.issuer_limit",
            "M",
            None,
            None,
            "type M read from the grouped '(M)' in the Spec; SYNTHETIC until OQ-04",
        ),
        (
            "pol.annual_limit",
            "M",
            None,
            None,
            "type M read from the grouped '(M)' in the Spec; SYNTHETIC until OQ-04",
        ),
        (
            "pol.cme_limit",
            "M",
            None,
            None,
            "type M read from the grouped '(M)' in the Spec; SYNTHETIC until OQ-04",
        ),
        ("pol.cme_utilised", "M", None, None, "SYNTHETIC until OQ-04"),
        ("pol.exposure_as_on_date", "D", None, None, "SYNTHETIC until OQ-04"),
        ("pol.version", "T", None, None, "SYNTHETIC until OQ-04"),
        ("pol.stop_loss_pct", "P", None, None, "SYNTHETIC until OQ-04"),
    ],
}
EXTENSIONS: list[tuple[str, str, str, bool, str, list[str], str]] = [
    (
        "bs.ppe",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Property, plant and equipment"],
        "balance-sheet line",
    ),
    (
        "bs.rou_assets",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Right of use assets", "Right-of-use assets"],
        "balance-sheet line",
    ),
    (
        "bs.intangible_assets",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Intangible assets", "Other intangible assets"],
        "balance-sheet line",
    ),
    (
        "bs.cwip",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Capital work-in-progress", "Capital work in progress"],
        "balance-sheet line",
    ),
    (
        "bs.total_non_current_assets",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Total non-current assets"],
        "balance-sheet subtotal",
    ),
    (
        "bs.other_bank_balances",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Bank balances other than cash and cash equivalents", "Other bank balances"],
        "balance-sheet line",
    ),
    (
        "fin.equity_share_capital",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Equity share capital"],
        "balance-sheet line",
    ),
    (
        "fin.other_equity",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Other equity"],
        "balance-sheet line",
    ),
    (
        "bs.total_non_current_liabilities",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Total non-current liabilities"],
        "balance-sheet subtotal",
    ),
    (
        "bs.other_current_liabilities",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Other current liabilities"],
        "balance-sheet line",
    ),
    (
        "bs.total_liabilities",
        "financials",
        "M",
        True,
        "Restated Financial Information",
        ["Total liabilities"],
        "balance-sheet subtotal",
    ),
    (
        "fin.total_liabilities_and_equity",
        "financials",
        "M",
        True,
        "Restated Financial Information",
        ["Total equity and liabilities", "Total liabilities and equity"],
        "balance-sheet total",
    ),
    (
        "fin.interest_income",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Interest income"],
        "lender P&L income line",
    ),
    (
        "fin.impairment_financial_instruments",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Impairment on financial instruments"],
        "lender P&L impairment line",
    ),
    (
        "fin.change_in_inventories",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        [
            "Changes in inventories of finished goods, work-in-progress and stock-in-trade",
            "Changes in inventories",
        ],
        "P&L expense line",
    ),
    (
        "fin.other_expenses",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Other expenses", "Others expenses"],
        "P&L expense line",
    ),
    (
        "fin.exceptional_items",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Exceptional items"],
        "P&L line",
    ),
    (
        "fin.current_tax",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Current tax"],
        "component of fin.tax_expense",
    ),
    (
        "fin.mat_credit",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["MAT credit entitlement", "Minimum alternate tax credit"],
        "component of fin.tax_expense",
    ),
    (
        "fin.deferred_tax",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Deferred tax", "Deferred tax charge / (credit)"],
        "component of fin.tax_expense",
    ),
    (
        "fin.other_comprehensive_income",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Other comprehensive income"],
        "P&L OCI subtotal",
    ),
    (
        "fin.total_comprehensive_income",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Total comprehensive income for the year / period"],
        "P&L comprehensive income line",
    ),
    (
        "fin.investments",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Investments"],
        "balance-sheet line",
    ),
    (
        "fin.debt_securities",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Debt securities"],
        "balance-sheet liability line",
    ),
    (
        "fin.subordinated_liabilities",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Subordinated liabilities"],
        "balance-sheet liability line",
    ),
    (
        "cf.profit_before_tax",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Restated profit before tax", "Profit before tax (cash flows)"],
        "cash-flow starting line",
    ),
    (
        "holding.pre_offer_shares",
        "cap",
        "N",
        False,
        "Capital Structure",
        ["Pre-Offer equity shares held", "Number of Equity Shares"],
        "per-holder pre-Offer share count",
    ),
    (
        "holding.pre_offer_pct",
        "cap",
        "P",
        False,
        "Capital Structure",
        ["Percentage of pre-Offer equity share capital"],
        "per-holder pre-Offer shareholding %",
    ),
    (
        "offer.weighted_avg_cost",
        "cap",
        "M",
        False,
        "Cover / Capital Structure",
        ["Weighted average cost of acquisition per Equity Share"],
        "per-seller WACA in INR per share",
    ),
    (
        "lockin.anchor_50pct_period",
        "cap",
        "T",
        False,
        "Capital Structure",
        ["Lock-in of 50% of Equity Shares Allotted to Anchor Investors"],
        "anchor lock-in period",
    ),
    (
        "lockin.anchor_other_50pct_period",
        "cap",
        "T",
        False,
        "Capital Structure",
        ["Lock-in of remaining 50% of Equity Shares Allotted to Anchor Investors"],
        "anchor lock-in period",
    ),
    (
        "lockin.non_promoter_pre_offer",
        "cap",
        "T",
        False,
        "Capital Structure",
        [
            "Lock-in of pre-Offer Equity Share capital held by persons other than Promoters"
        ],
        "Regulation 17 lock-in period",
    ),
    (
        "legal.materiality_turnover_2pct",
        "risk_litigation",
        "M",
        False,
        "Outstanding Litigation",
        ["2% of turnover as per Restated Consolidated Financial Statements"],
        "materiality policy threshold",
    ),
    (
        "legal.materiality_networth_2pct",
        "risk_litigation",
        "M",
        False,
        "Outstanding Litigation",
        ["2% of net worth as per Restated Consolidated Financial Statements"],
        "materiality policy threshold",
    ),
    (
        "legal.materiality_pat_5pct_avg",
        "risk_litigation",
        "M",
        False,
        "Outstanding Litigation",
        ["5% of average absolute profit/loss after tax"],
        "materiality policy threshold",
    ),
    (
        "legal.material_creditor_threshold",
        "risk_litigation",
        "M",
        False,
        "Outstanding Litigation",
        ["Material creditor threshold", "Dues exceeding 5% of total trade payables"],
        "material creditor materiality policy",
    ),
    (
        "objects.proceeds_to_company",
        "objects",
        "T",
        False,
        "Objects of the Offer",
        ["Proceeds of the Offer to the Company", "Utilisation of the Offer Proceeds"],
        "proceeds statement",
    ),
    (
        "objects.purpose",
        "objects",
        "T",
        False,
        "Objects of the Offer",
        ["Objects of the Offer", "Achieve the benefits of listing"],
        "objects summary statement",
    ),
    (
        "capital.authorised_equity_shares",
        "cap",
        "N",
        False,
        "Capital Structure",
        ["Authorised share capital (number of equity shares)"],
        "authorised equity share count",
    ),
    (
        "capital.securities_premium_before_offer",
        "cap",
        "M",
        False,
        "Capital Structure",
        ["Securities premium account before the Offer"],
        "securities premium balance",
    ),
    (
        "valuation.eps_basic_weighted_avg",
        "valuation",
        "M",
        False,
        "Basis for Offer Price",
        ["Weighted average basic EPS"],
        "disclosed weighted average basic EPS",
    ),
    (
        "valuation.eps_diluted_weighted_avg",
        "valuation",
        "M",
        False,
        "Basis for Offer Price",
        ["Weighted average diluted EPS"],
        "disclosed weighted average diluted EPS",
    ),
    (
        "valuation.ronw_weighted_avg",
        "valuation",
        "P",
        False,
        "Basis for Offer Price",
        ["Weighted average Return on Net Worth"],
        "disclosed weighted average RoNW",
    ),
    (
        "valuation.peer_pe_highest",
        "valuation",
        "N",
        False,
        "Basis for Offer Price",
        ["Industry peer group P/E Highest"],
        "industry peer P/E highest",
    ),
    (
        "valuation.peer_pe_lowest",
        "valuation",
        "N",
        False,
        "Basis for Offer Price",
        ["Industry peer group P/E Lowest"],
        "industry peer P/E lowest",
    ),
    (
        "valuation.peer_pe_average",
        "valuation",
        "N",
        False,
        "Basis for Offer Price",
        ["Industry peer group P/E Average"],
        "industry peer P/E average",
    ),
    (
        "issue.document_date",
        "issue",
        "D",
        False,
        "Cover Page",
        ["Red Herring Prospectus Dated"],
        "offer document date",
    ),
    (
        "issue.board_authorisation_date",
        "issue",
        "D",
        False,
        "The Offer",
        ["Board resolution authorising the Offer"],
        "board authorisation date",
    ),
    (
        "issue.designated_stock_exchange",
        "issue",
        "T",
        False,
        "Cover Page",
        ["Designated Stock Exchange"],
        "designated stock exchange",
    ),
    (
        "issue.upi_mandate_end",
        "issue",
        "T",
        False,
        "Cover Page",
        ["UPI mandate end time and date"],
        "UPI mandate cut-off",
    ),
    (
        "issue.anchor_max_share_of_qib",
        "issue",
        "P",
        False,
        "The Offer",
        ["Maximum QIB Portion allocated to Anchor Investors"],
        "anchor share of QIB",
    ),
    (
        "issue.mutual_fund_share_net_qib",
        "issue",
        "P",
        False,
        "The Offer",
        ["Available for allocation to Mutual Funds only"],
        "mutual fund reservation in Net QIB",
    ),
    (
        "issue.nii_min_share_net_offer",
        "issue",
        "P",
        False,
        "The Offer",
        ["Allocation to Non-Institutional Bidders"],
        "NII minimum share of Net Offer",
    ),
    (
        "issue.employee_max_bid",
        "issue",
        "M",
        False,
        "The Offer",
        ["Maximum Bid Amount under Employee Reservation Portion"],
        "employee maximum bid",
    ),
    (
        "issuer.registration_number",
        "issuer",
        "T",
        False,
        "General Information",
        ["Registration Number"],
        "RoC registration number",
    ),
    (
        "issuer.corporate_office",
        "issuer",
        "T",
        False,
        "General Information",
        ["Corporate Office"],
        "corporate office address",
    ),
    (
        "issuer.roc",
        "issuer",
        "T",
        False,
        "General Information",
        ["Address of the RoC", "Registrar of Companies"],
        "Registrar of Companies",
    ),
    (
        "issuer.compliance_officer",
        "issuer",
        "T",
        False,
        "General Information",
        ["Company Secretary and Compliance Officer"],
        "compliance officer name",
    ),
    (
        "issuer.statutory_auditor_frn",
        "issuer",
        "T",
        False,
        "Cover Page",
        ["Statutory Auditor FRN"],
        "statutory auditor firm registration number",
    ),
    (
        "rating.validity",
        "market_rating",
        "T",
        False,
        "Rating Rationale",
        ["Rating Validity", "Valid up to"],
        "rating validity period or expiry",
    ),
    (
        "anchor.post_anchor_shares",
        "anchor",
        "N",
        False,
        "Post-Anchor Parameters",
        ["Post-Anchor Equity Shares", "Post-Anchor Shares"],
        "post-anchor equity share count",
    ),
    (
        "fin.loans",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Loans"],
        "Schedule III Div III NBFC loans asset line",
    ),
    (
        "fin.borrowings_other_than_debt_securities",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Borrowings (other than debt securities)"],
        "Schedule III Div III NBFC borrowings other than debt securities",
    ),
    (
        "fin.total_financial_assets",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Total Financial Assets", "1 Financial Assets"],
        "Schedule III Div III total financial assets subtotal",
    ),
    (
        "fin.total_non_financial_assets",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Total Non-Financial Assets", "2 Non-Financial Assets"],
        "Schedule III Div III total non-financial assets subtotal",
    ),
    (
        "fin.total_financial_liabilities",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Total Financial Liabilities", "3 Financial Liabilities"],
        "Schedule III Div III total financial liabilities subtotal",
    ),
    (
        "fin.total_non_financial_liabilities",
        "financials",
        "M",
        False,
        "Restated Financial Information",
        ["Total Non-Financial Liabilities", "4 Non-Financial Liabilities"],
        "Schedule III Div III total non-financial liabilities subtotal",
    ),
    (
        "fin.cash_end_of_period",
        "financials",
        "M",
        False,
        "Restated Cash Flow Statement",
        [
            "Cash and cash equivalents at the end of the year",
            "Cash and cash equivalents as at the end of the year",
        ],
        "closing cash and cash equivalents on statement of cash flows",
    ),
    (
        "fin.net_change_cash",
        "financials",
        "M",
        False,
        "Restated Cash Flow Statement",
        [
            "Net increase / (decrease) in cash and cash equivalents",
            "Net (decrease)/increase in cash and cash equivalents",
        ],
        "net increase or decrease in cash and cash equivalents",
    ),
]

GROUP_NAMES = {
    "A.1": "issuer",
    "A.2": "issue",
    "A.3": "cap",
    "A.4": "financials",
    "A.7": "market_rating",
    "A.5": "ratios_disclosed",
    "A.6": "valuation",
    "A.8": "objects",
    "A.9": "risk_litigation",
    "A.10": "anchor",
    "A.11": "policy_inputs",
}


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _type(raw: str) -> str | None:
    match = re.match(r"([MNPDTEL])\b", raw.strip())
    return match.group(1) if match else None


def _tables(annex: str) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    section, header = "", []
    for line in annex.splitlines():
        heading = re.match(r"### (A\.\d+)", line)
        if heading:
            section, header = heading.group(1), []
            continue
        if not line.startswith("|") or not section:
            continue
        cells = _cells(line)
        if cells[0] == "Key":
            header = cells
            continue
        if set(cells[0]) <= {"-", " "}:
            continue
        row = dict(zip(header, cells, strict=False))
        notes = (
            row.get("Synonyms / notes") or row.get("Synonyms") or row.get("Notes") or ""
        )
        out.setdefault(section, []).append(
            {
                "keys": KEY.findall(row["Key"]),
                "type": _type(row["Type"]),
                "critical": {"C": True, "N": False}.get(row.get("Crit", "")),
                "section": row.get("Section") or None,
                "synonyms": QUOTED.findall(notes),
                "note": QUOTED.sub("", notes).strip(" ,;"),
                "period": row.get("Period") or None,
                "source_tier": row.get("Source tier") or None,
            }
        )
    return out


def build() -> dict:
    text = SPEC.read_text(encoding="utf-8")
    annex = text[text.index("## Annex A.") : text.index("## Annex B.")]
    fields: list[dict] = []
    for section, rows in _tables(annex).items():
        for r in rows:
            for key in r["keys"]:
                fields.append(
                    {
                        "key": key,
                        "group": GROUP_NAMES[section],
                        "type": r["type"],
                        "period": r["period"],
                        "critical": r["critical"],
                        "section": r["section"],
                        "synonyms": r["synonyms"],
                        "source_tier": r["source_tier"],
                        "note": r["note"],
                    }
                )
    for section, rows in PROSE.items():
        for key, typ, crit, sect, note in rows:
            fields.append(
                {
                    "key": key,
                    "group": GROUP_NAMES[section],
                    "type": typ,
                    "period": None,
                    "critical": crit,
                    "section": sect,
                    "synonyms": [],
                    "source_tier": None,
                    "note": note,
                }
            )
    for key, group, typ, crit, sect, syns, note in EXTENSIONS:
        fields.append(
            {
                "key": key,
                "group": group,
                "type": typ,
                "period": None,
                "critical": crit,
                "section": sect,
                "synonyms": syns,
                "source_tier": None,
                "note": note,
            }
        )
    return {
        "source": "Spec Annex A (142 fields) + Part 1 extracted field extensions (61 fields)",
        "fields": fields,
    }


if __name__ == "__main__":
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(
        yaml.safe_dump(build(), sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    print(len(build()["fields"]), "fields written")
