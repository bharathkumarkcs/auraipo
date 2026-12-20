# Accuracy against verified answers: UNSEEN_W6 fresh unseen set, round 1 (scored once)

Set: UNSEEN_W6 fresh unseen set, round 1 (scored once). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| ArohanFinancialServices_DRHP_SEBI.pdf | 25 | 21 | 0 | 0 | 0 | 0 | 4 | 84.0% | 100.0% | 0 |
| BhadoraIndustries_DRHP_NSE_Emerge.pdf | 25 | 16 | 0 | 0 | 0 | 0 | 9 | 64.0% | 100.0% | 0 |
| HindustanCocaColaHoldings_DRHP_SEBI.pdf | 23 | 19 | 4 | 0 | 0 | 0 | 0 | 82.6% | 82.6% | 1 |
| IlJinElectronics_DRHP_SEBI.pdf | 24 | 20 | 0 | 0 | 0 | 0 | 4 | 83.3% | 100.0% | 1 |
| MeganetTechnologies_DRHP_SEBI.pdf | 25 | 23 | 1 | 0 | 0 | 0 | 1 | 92.0% | 95.8% | 0 |
| Navi_DRHP_SEBI.pdf | 27 | 18 | 4 | 0 | 0 | 0 | 5 | 66.7% | 81.8% | 2 |
| PoojaLogistics_DRHP_NSE_Emerge.pdf | 18 | 10 | 0 | 1 | 6 | 0 | 1 | 55.6% | 58.8% | 0 |
| PrasadityaArc_DRHP_SEBI.pdf | 25 | 24 | 0 | 1 | 0 | 0 | 0 | 96.0% | 96.0% | 1 |
| SitaramDenims_DRHP_SEBI.pdf | 28 | 24 | 0 | 0 | 0 | 0 | 4 | 85.7% | 100.0% | 0 |
| SmartdataEnterprises_DRHP_NSE_Emerge.pdf | 27 | 19 | 0 | 0 | 0 | 0 | 8 | 70.4% | 100.0% | 1 |
| **All (10 documents)** | 247 | 194 | 9 | 2 | 6 | 0 | 36 | **78.5%** | **91.9%** | 6 |

Wrong values shown in the asked slot: 11; of these, carrying a doubt flag: 4.

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.net_worth | 19 | MISSING 10, WRONG_VALUE 9 |
| fin.contingent_liabilities | 14 | MISSING 14 |
| fin.pat | 7 | MISSING 4, WRONG_PERIOD 3 |
| fin.revenue_from_operations | 7 | MISSING 4, WRONG_PERIOD 3 |
| issuer.legal_name | 2 | MISSING 2 |
| issue.fresh_shares | 2 | MISSING 2 |
| fin.eps_diluted | 1 | WRONG_PAGE 1 |
| fin.cfo | 1 | WRONG_PAGE 1 |

## Not correct (row level)

- ArohanFinancialServices_DRHP_SEBI.pdf: fin.pat 2025-12-31 = 607.44: MISSING
- ArohanFinancialServices_DRHP_SEBI.pdf: fin.pat 2025-03-31 = 1096.86: MISSING
- ArohanFinancialServices_DRHP_SEBI.pdf: fin.pat 2024-03-31 = 3138.21: MISSING
- ArohanFinancialServices_DRHP_SEBI.pdf: fin.pat 2023-03-31 = 707.16: MISSING
- BhadoraIndustries_DRHP_NSE_Emerge.pdf: issuer.legal_name STATIC = BHADORA INDUSTRIES LIMITED: MISSING
- BhadoraIndustries_DRHP_NSE_Emerge.pdf: issue.fresh_shares STATIC = 5400000: MISSING
- BhadoraIndustries_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2024-09-30 = 4576.83: MISSING
- BhadoraIndustries_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2024-03-31 = 8139.32: MISSING
- BhadoraIndustries_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2023-03-31 = 1844.03: MISSING
- BhadoraIndustries_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2022-03-31 = 1459.77: MISSING
- BhadoraIndustries_DRHP_NSE_Emerge.pdf: fin.net_worth 2024-09-30 = 1408.81: MISSING
- BhadoraIndustries_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2024-09-30 = 506.25: MISSING
- BhadoraIndustries_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2024-03-31 = 502.72: MISSING
- HindustanCocaColaHoldings_DRHP_SEBI.pdf: fin.net_worth 2026-06-30 = 101913.00: WRONG_VALUE
- HindustanCocaColaHoldings_DRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 97651.44: WRONG_VALUE
- HindustanCocaColaHoldings_DRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 96541.84: WRONG_VALUE
- HindustanCocaColaHoldings_DRHP_SEBI.pdf: fin.net_worth 2024-03-31 = 89012.71: WRONG_VALUE
- HindustanCocaColaHoldings_DRHP_SEBI.pdf: value shown on a blank field: issue.fresh_issue_amount
- IlJinElectronics_DRHP_SEBI.pdf: fin.net_worth 2026-06-30 = 317327.09 | 266372.71: MISSING
- IlJinElectronics_DRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 317114.92 | 266118.86: MISSING
- IlJinElectronics_DRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 50268.98: MISSING
- IlJinElectronics_DRHP_SEBI.pdf: fin.net_worth 2024-03-31 = 12586.46: MISSING
- IlJinElectronics_DRHP_SEBI.pdf: value shown on a blank field: issue.ofs_shares
- MeganetTechnologies_DRHP_SEBI.pdf: fin.net_worth 2026-09-30 = 1622.62: MISSING
- MeganetTechnologies_DRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 812.82: WRONG_VALUE
- Navi_DRHP_SEBI.pdf: issuer.legal_name STATIC = NAVI LIMITED: MISSING
- Navi_DRHP_SEBI.pdf: fin.net_worth 2026-09-30 = 42823.47: WRONG_VALUE
- Navi_DRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 41072.85: WRONG_VALUE
- Navi_DRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 40035.73: WRONG_VALUE
- Navi_DRHP_SEBI.pdf: fin.net_worth 2024-03-31 = 40663.18: WRONG_VALUE
- Navi_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-09-30 = 243.46: MISSING
- Navi_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-03-31 = 237.40: MISSING
- Navi_DRHP_SEBI.pdf: fin.contingent_liabilities 2025-03-31 = 48.36: MISSING
- Navi_DRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 11.00: MISSING
- Navi_DRHP_SEBI.pdf: value shown on a blank field: issue.ofs_shares
- Navi_DRHP_SEBI.pdf: value shown on a blank field: issue.total_size_gross
- PoojaLogistics_DRHP_NSE_Emerge.pdf: issue.fresh_shares STATIC = 3846000: MISSING
- PoojaLogistics_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2025-03-31 = 13358.38 | 14877.10: WRONG_PERIOD
- PoojaLogistics_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2024-03-31 = 11866.78 | 12375.26: WRONG_PERIOD
- PoojaLogistics_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2023-03-31 = 11059.28: WRONG_PERIOD
- PoojaLogistics_DRHP_NSE_Emerge.pdf: fin.pat 2025-03-31 = 960.78 | 1102.23: WRONG_PERIOD
- PoojaLogistics_DRHP_NSE_Emerge.pdf: fin.pat 2024-03-31 = 554.25 | 573.14: WRONG_PERIOD
- PoojaLogistics_DRHP_NSE_Emerge.pdf: fin.pat 2023-03-31 = 134.91: WRONG_PERIOD
- PoojaLogistics_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2023-03-31 = 1.35: WRONG_PAGE
- PrasadityaArc_DRHP_SEBI.pdf: fin.cfo 2024-03-31 = 546.68: WRONG_PAGE
- PrasadityaArc_DRHP_SEBI.pdf: value shown on a blank field: issue.ofs_shares
- SitaramDenims_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-06-30 = 129.50: MISSING
- SitaramDenims_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-03-31 = 140.30: MISSING
- SitaramDenims_DRHP_SEBI.pdf: fin.contingent_liabilities 2025-03-31 = 153.48: MISSING
- SitaramDenims_DRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 159.72: MISSING
- SmartdataEnterprises_DRHP_NSE_Emerge.pdf: fin.net_worth 2025-09-30 = 9022.25 | 9076.47: MISSING
- SmartdataEnterprises_DRHP_NSE_Emerge.pdf: fin.net_worth 2025-03-31 = 7927.74 | 8020.09: MISSING
- SmartdataEnterprises_DRHP_NSE_Emerge.pdf: fin.net_worth 2024-03-31 = 6028.13 | 6119.17: MISSING
- SmartdataEnterprises_DRHP_NSE_Emerge.pdf: fin.net_worth 2023-03-31 = 5403.50: MISSING
- SmartdataEnterprises_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2025-09-30 = 256.83: MISSING
- SmartdataEnterprises_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2025-03-31 = 256.83: MISSING
- SmartdataEnterprises_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2024-03-31 = 256.83: MISSING
- SmartdataEnterprises_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2023-03-31 = 256.83: MISSING
- SmartdataEnterprises_DRHP_NSE_Emerge.pdf: value shown on a blank field: issue.ofs_shares
