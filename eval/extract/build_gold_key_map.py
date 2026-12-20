"""Write fields/gold_key_map.yaml: gold keys -> Annex A dictionary keys (P3.1).

A mapping is written only where the gold key and the dictionary key name the same thing (same
concept, same kind of value). EXACT = same meaning; REVIEW = same topic but a human should confirm
(period, scope or shape may differ). Every other gold key is listed as unmapped with the reason.
No dictionary key is invented. The gold file is a DRAFT. Run: python eval/extract/build_gold_key_map.py
"""

from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
GOLD = ROOT / "eval" / "gold" / "tonbo_rhp_gold_draft.csv"
DICT = ROOT / "fields" / "field_dictionary.yaml"
OUT = ROOT / "fields" / "gold_key_map.yaml"

IDENTITY = """issuer.legal_name issuer.cin issuer.registered_office issuer.board issuer.promoters issuer.brlm
issuer.registrar issuer.statutory_auditor issuer.listing_exchanges issue.type issue.face_value issue.ofs_shares
issue.employee_reservation_shares fin.revenue_from_operations fin.other_income fin.total_income
fin.cost_of_materials fin.employee_cost fin.total_expenses fin.depreciation_amortisation fin.finance_costs
fin.pbt fin.pat fin.eps_basic fin.eps_diluted bs.ppe bs.rou_assets bs.intangible_assets bs.cwip
bs.total_non_current_assets bs.other_bank_balances
bs.total_non_current_liabilities bs.other_current_liabilities bs.total_liabilities
fin.change_in_inventories fin.other_expenses fin.exceptional_items
fin.current_tax fin.mat_credit fin.deferred_tax fin.total_comprehensive_income cf.profit_before_tax
holding.pre_offer_shares holding.pre_offer_pct offer.weighted_avg_cost lockin.anchor_50pct_period
lockin.anchor_other_50pct_period lockin.non_promoter_pre_offer legal.materiality_turnover_2pct
legal.materiality_networth_2pct legal.materiality_pat_5pct_avg legal.material_creditor_threshold
objects.proceeds_to_company objects.purpose capital.authorised_equity_shares
capital.securities_premium_before_offer valuation.eps_basic_weighted_avg
valuation.eps_diluted_weighted_avg valuation.ronw_weighted_avg valuation.peer_pe_highest
valuation.peer_pe_lowest valuation.peer_pe_average issue.document_date issue.board_authorisation_date
issue.designated_stock_exchange issue.upi_mandate_end issue.anchor_max_share_of_qib
issue.mutual_fund_share_net_qib issue.nii_min_share_net_offer issue.employee_max_bid
issuer.registration_number issuer.corporate_office issuer.roc issuer.compliance_officer
issuer.statutory_auditor_frn""".split()
# gold key -> (dictionary key, EXACT or REVIEW, note)
MAPPED: dict[str, tuple[str, str, str]] = {
    "issue.bid_open_date": ("issue.open_date", "EXACT", ""),
    "issue.bid_close_date": ("issue.close_date", "EXACT", ""),
    "issue.anchor_bidding_date": ("issue.anchor_bid_date", "EXACT", ""),
    "issue.price_floor": ("issue.price_band_floor", "EXACT", ""),
    "issue.price_cap": ("issue.price_band_cap", "EXACT", ""),
    "issue.ofs_value": ("issue.ofs_amount", "EXACT", "aggregate Offer-for-Sale amount"),
    "issue.pre_offer_shares": ("cap.pre_issue_shares", "EXACT", "pre-Offer = pre-issue"),
    "issue.post_offer_shares": ("cap.post_issue_shares", "EXACT", "post-Offer = post-issue"),
    "bs.cash_and_bank": ("fin.cash_equivalents", "EXACT", "balance-sheet line"),
    "bs.equity_share_capital": ("fin.equity_share_capital", "EXACT", "balance-sheet line"),
    "bs.other_equity": ("fin.other_equity", "EXACT", "balance-sheet line"),
    "bs.total_equity_and_liabilities": ("fin.total_liabilities_and_equity", "EXACT", "balance-sheet total"),
    "bs.total_assets": ("fin.total_assets", "EXACT", "balance-sheet line"),
    "bs.total_equity": ("fin.total_equity", "EXACT", ""),
    "bs.trade_receivables": ("fin.trade_receivables", "EXACT", ""),
    "bs.inventories": ("fin.inventories", "EXACT", ""),
    "bs.total_current_assets": ("fin.current_assets", "EXACT", ""),
    "bs.total_current_liabilities": ("fin.current_liabilities", "EXACT", ""),
    "cf.net_cash_operating": ("fin.cfo", "EXACT", ""),
    "cf.net_cash_investing": ("fin.cfi", "EXACT", ""),
    "cf.net_cash_financing": ("fin.cff", "EXACT", ""),
    "bs.long_term_borrowings": ("fin.borrowings_noncurrent", "REVIEW", "gold is the single line 'Long Term Borrowings'; the dictionary key may include other non-current borrowings"),
    "bs.short_term_borrowings": ("fin.borrowings_current", "REVIEW", "same doubt as long-term borrowings"),
    "issue.offer_expenses": ("obj.issue_expenses_total", "REVIEW", "Offer expenses estimate; dictionary key sits under objects"),
    "capital.paid_up_equity_value": ("cap.paid_up_pre", "REVIEW", "value in INR; dictionary says point-in-time pre-Offer"),
    "issue.fresh_issue": ("issue.fresh_issue_amount", "REVIEW", "gold value is a statement (no fresh issue), dictionary type is money"),
    "offer.selling_shareholder_shares": ("cap.selling_shareholders", "REVIEW", "gold has one row per holder; dictionary key is a list"),
    "valuation.pe_at_cap_price": ("val.pe_at_cap_disclosed", "REVIEW", ""),
    "valuation.nav_per_share": ("ratio.nav_per_share_disclosed", "REVIEW", "gold has two rows (periods)"),
    "valuation.ronw_pct": ("ratio.ronw_disclosed", "REVIEW", "gold has four rows (periods)"),
}  # fmt: skip
UNMAPPED_REASON: dict[str, str] = {
    "capital.authorised_equity_shares": "gold is a share count; cap.authorised_capital is an amount",
    "capital.securities_premium_before_offer": "no Annex A key",
    "cf.profit_before_tax": "no Annex A key for the cash-flow PBT line (fin.pbt is the P&L line)",
    "fin.current_tax": "component of fin.tax_expense; no key of its own",
    "fin.deferred_tax": "component of fin.tax_expense; no key of its own",
    "fin.mat_credit": "component of fin.tax_expense; no key of its own",
    "fin.total_comprehensive_income": "no Annex A key",
    "lockin.anchor_50pct_period": "gold is a period text; anchor.lockin_90_shares is a share count",
    "lockin.anchor_other_50pct_period": "gold is a period text; anchor.lockin_30_shares is a share count",
}  # fmt: skip


def gold_keys() -> list[str]:
    with GOLD.open(encoding="utf-8-sig", newline="") as handle:
        return sorted(
            {re.sub(r"\[.*\]$", "", r["key"]) for r in csv.DictReader(handle)}
        )


def build() -> dict[str, object]:
    dictionary = {
        f["key"] for f in yaml.safe_load(DICT.read_text(encoding="utf-8"))["fields"]
    }
    mapped: dict[str, dict[str, str]] = {}
    unmapped: dict[str, str] = {}
    for key in gold_keys():
        if key in IDENTITY:
            mapped[key] = {
                "dictionary_key": key,
                "confidence": "EXACT",
                "note": "same key",
            }
        elif key in MAPPED:
            target, confidence, note = MAPPED[key]
            mapped[key] = {
                "dictionary_key": target,
                "confidence": confidence,
                "note": note,
            }
        else:
            unmapped[key] = UNMAPPED_REASON.get(key, "no Annex A key names this")
    missing = sorted({m["dictionary_key"] for m in mapped.values()} - dictionary)
    if missing:
        raise SystemExit(f"targets not in the dictionary: {missing}")
    return {
        "source": "gold keys from the DRAFT gold file; dictionary keys from Spec Annex A. No key invented.",
        "mapped": mapped, "unmapped": unmapped,
    }  # fmt: skip


if __name__ == "__main__":
    result = build()
    OUT.write_text(
        yaml.safe_dump(result, sort_keys=False, allow_unicode=True, width=120),
        encoding="utf-8",
    )
    print(len(result["mapped"]), "mapped,", len(result["unmapped"]), "unmapped", file=sys.stdout)  # type: ignore[arg-type]
