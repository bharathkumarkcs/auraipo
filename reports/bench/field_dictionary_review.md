# Field dictionary review against Spec Annex A mandatory/critical fields

- Dictionary entries reviewed: **211** (`fields/field_dictionary.yaml`)
- Critical (`critical: true`, Annex A `Crit: C`) entries: **64**
- Critical fields with no rule or extractor in Wave 1: **29** (now **0** unowned: 19 covered by offer-document extractors/Reader B in A28, 10 covered by companion-document readers in A15/A16/A17)
- Total dictionary fields with no direct rule/extractor: **60**

## Critical fields (`critical: true`) from the 29-field review and owner task/rule

| Key | Group | Spec section | Owner / rule |
|---|---|---|---|
| `issuer.industry` | issuer | Industry Overview | A28 — `ReaderB` (`app/rag/reader_b.py`) prose extraction + citation check |
| `issue.fresh_issue_amount` | issue | The Offer | A28 — `facts_offer.py` (`Fresh Issue` / pure OFS zero rule) |
| `issue.total_size_gross` | issue | The Offer | A28 — `facts_offer.py` (gross offer size / `[●]` -> `NOT_DISCLOSED`) |
| `issue.fresh_shares` | issue | The Offer | A28 — `facts_offer.py` (`Fresh Issue` shares / pure OFS zero rule) |
| `issue.lot_size` | issue | Terms of the Offer | A15 / A17 — companion Price Band Ad / `public_snapshot.py` |
| `issue.min_application_amount` | issue | Terms of the Offer | A15 — companion Price Band Ad (`read_price_band_ad`) |
| `issue.qib_shares` | issue | Offer Structure | A28 — `facts_offer.py` (`QIB Portion` / `[●]` -> `NOT_DISCLOSED`) |
| `issue.nii_shares` | issue | Offer Structure | A28 — `facts_offer.py` (`Non-Institutional Portion` / `[●]`) |
| `issue.retail_shares` | issue | Offer Structure | A28 — `facts_offer.py` (`Retail Portion` / `[●]`) |
| `issue.qib_pct` | issue | Offer Structure | A28 — `facts_offer.py` (% of Net Offer to QIB) |
| `issue.nii_pct` | issue | Offer Structure | A28 — `facts_offer.py` (% of Net Offer to NII) |
| `issue.retail_pct` | issue | Offer Structure | A28 — `facts_offer.py` (% of Net Offer to Retail) |
| `issue.anchor_portion_shares` | issue | Offer Structure | A28 — `facts_offer.py` (`Anchor Investor Portion` / `[●]`) |
| `cap.promoter_post_pct` | cap | Capital Structure | A28 — `facts_offer.py` (post-Offer Capital Structure / `[●]`) |
| `cap.public_post_pct` | cap | Capital Structure | A28 — `facts_offer.py` (post-Offer Capital Structure / `[●]`) |
| `cap.public_post_shares` | cap | Capital Structure | A28 — `facts_offer.py` (post-Offer Capital Structure / `[●]`) |
| `fin.net_worth` | financials | Summary Financial Information | A28 — `facts_offer.py` (explicit closing/average + scope basis required) |
| `rating.agency` | market_rating | None | A15 — `companion_documents.py` (`read_rating_rationale`) |
| `rating.grade` | market_rating | None | A15 — `companion_documents.py` (`read_rating_rationale`) |
| `rating.outlook` | market_rating | None | A15 — `companion_documents.py` (`read_rating_rationale`) |
| `rating.date` | market_rating | None | A15 — `companion_documents.py` (`read_rating_rationale`) |
| `obj.items` | objects | None | A28 — `ReaderB` (`app/rag/reader_b.py`) prose/table extraction + citation check |
| `obj.total_fresh_utilisation` | objects | None | A28 — `facts_offer.py` / `ReaderB` (`Objects of the Offer` / zero on pure OFS) |
| `lit.total_cases_count` | risk_litigation | None | A28 — `ReaderB` (`app/rag/reader_b.py`) prose extraction + citation check |
| `anchor.investors` | anchor | None | A16 — `anchor_table.py` (`read_anchor_table`) |
| `anchor.total_shares` | anchor | None | A15 / A16 — `companion_documents.py` / `anchor_table.py` |
| `anchor.total_amount` | anchor | None | A15 / A16 — `companion_documents.py` / `anchor_table.py` |
| `anchor.price` | anchor | None | A15 / A16 — `companion_documents.py` / `anchor_table.py` |
| `anchor.allotment_date` | anchor | None | A15 — `companion_documents.py` (`read_anchor_letter`) |

## Non-critical fields (`critical: false`) without an extractor

| Key | Group | Spec section |
|---|---|---|
| `issuer.incorporation_date` | issuer | Our Business / History |
| `issuer.group_name` | issuer | Our Promoters / Group |
| `issue.total_size_net_of_discount` | issue | The Offer |
| `issue.final_price` | issue | Anchor / NSE |
| `issue.allotment_date` | issue | Terms of the Offer |
| `issue.listing_date` | issue | Terms of the Offer |
| `issue.employee_discount_per_share` | issue | The Offer |
| `issue.pre_ipo_placement_amount` | issue | Capital Structure |
| `issue.pre_ipo_shares_sold` | issue | Capital Structure |
| `cap.fully_diluted_shares_post` | cap | Capital Structure |
| `cap.authorised_capital` | cap | Capital Structure |
| `cap.paid_up_post` | cap | Capital Structure |
| `cap.esop_outstanding` | cap | Capital Structure |
| `cap.pledged_shares` | cap | Capital Structure / Promoters |
| `cap.promoter_lockin_shares` | cap | Capital Structure |
| `fin.ebitda_disclosed` | financials | Summary / MD&A |
| `fin.pat_owners` | financials | Restated Financial Information |
| `fin.weighted_avg_shares` | financials | Restated Financial Information |
| `fin.trade_payables` | financials | Restated Financial Information |
| `fin.contingent_liabilities` | financials | Notes |
| `rating.instrument` | market_rating | None |
| `mkt.gmp_value` | market_rating | None |
| `mkt.subscription_snapshot` | market_rating | None |
| `ratio.roce_disclosed` | ratios_disclosed | Summary Financial Information or Basis for Issue Price |
| `ratio.debt_equity_disclosed` | ratios_disclosed | Summary Financial Information or Basis for Issue Price |
| `ratio.ebitda_margin_disclosed` | ratios_disclosed | Summary Financial Information or Basis for Issue Price |
| `ratio.pat_margin_disclosed` | ratios_disclosed | Summary Financial Information or Basis for Issue Price |
| `ratio.current_ratio_disclosed` | ratios_disclosed | Summary Financial Information or Basis for Issue Price |
| `val.pe_at_floor_disclosed` | valuation | Basis for Issue Price |
| `val.pb_disclosed` | valuation | Basis for Issue Price |
| `val.peers` | valuation | None |
| `val.basis_text` | valuation | None |
| `obj.debt_repayment_amount` | objects | None |
| `obj.capex_amount` | objects | None |
| `obj.general_corporate_purposes_amount` | objects | None |
| `lit.criminal_count` | risk_litigation | None |
| `lit.civil_material_count` | risk_litigation | None |
| `lit.tax_disputes_amount` | risk_litigation | None |
| `lit.regulatory_actions_count` | risk_litigation | None |
| `lit.promoter_litigation_count` | risk_litigation | None |
| `risk.customer_concentration_pct` | risk_litigation | None |
| `risk.supplier_concentration_pct` | risk_litigation | None |
| `risk.related_party_txn_amount` | risk_litigation | None |
| `risk.top_factors` | risk_litigation | None |
| `risk.auditor_qualifications` | risk_litigation | None |
| `anchor.num_applications` | anchor | None |
| `anchor.num_investors` | anchor | None |
| `anchor.lockin_30_shares` | anchor | None |
| `anchor.lockin_90_shares` | anchor | None |
| `pol.bank_existing_holding_shares` | policy_inputs | None |
| `pol.industry_exposure_by_group` | policy_inputs | None |
| `pol.issuer_limit` | policy_inputs | None |
| `pol.annual_limit` | policy_inputs | None |
| `pol.cme_limit` | policy_inputs | None |
| `pol.cme_utilised` | policy_inputs | None |
| `pol.exposure_as_on_date` | policy_inputs | None |
| `pol.version` | policy_inputs | None |
| `pol.stop_loss_pct` | policy_inputs | None |
