# Accuracy against verified answers: DEV

Set: DEV. Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| ConceptiaTechnologies_DRHP_NSE_Emerge.pdf | 20 | 3 | 5 | 0 | 0 | 0 | 12 | 15.0% | 37.5% | 0 |
| IflFinance_DRHP_SEBI.pdf | 16 | 12 | 0 | 0 | 0 | 0 | 4 | 75.0% | 100.0% | 0 |
| KkEmulsions_DRHP_NSE_Emerge.pdf | 15 | 1 | 0 | 0 | 0 | 0 | 14 | 6.7% | 100.0% | 1 |
| NexaDefenceIndia_DRHP_NSE_Emerge.pdf | 7 | 1 | 0 | 0 | 0 | 0 | 6 | 14.3% | 100.0% | 1 |
| QualianceInternational_DRHP_NSE_Emerge.pdf | 28 | 0 | 1 | 0 | 8 | 0 | 19 | 0.0% | 0.0% | 0 |
| RenfraEnergyIndia_DRHP_SEBI.pdf | 13 | 8 | 0 | 0 | 0 | 0 | 5 | 61.5% | 100.0% | 0 |
| RkbGlobal_DRHP_SEBI.pdf | 27 | 13 | 2 | 0 | 0 | 0 | 12 | 48.1% | 86.7% | 0 |
| SkyAlloysAndPower_DRHP_SEBI.pdf | 25 | 5 | 2 | 5 | 4 | 0 | 9 | 20.0% | 31.2% | 0 |
| TrenzetInfra_DRHP_SEBI.pdf | 11 | 1 | 1 | 0 | 8 | 0 | 1 | 9.1% | 10.0% | 0 |
| VaibhavVyapaar_DRHP_NSE_Emerge.pdf | 19 | 1 | 1 | 0 | 9 | 0 | 8 | 5.3% | 9.1% | 1 |
| **All (10 documents)** | 181 | 45 | 12 | 5 | 29 | 0 | 90 | **24.9%** | **49.5%** | 3 |

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.pat | 27 | MISSING 9, WRONG_PERIOD 15, WRONG_VALUE 3 |
| fin.ebitda_disclosed | 23 | MISSING 23 |
| fin.eps_diluted | 21 | MISSING 18, WRONG_PERIOD 3 |
| fin.net_worth | 15 | MISSING 15 |
| fin.revenue_from_operations | 15 | MISSING 8, WRONG_PERIOD 7 |
| issuer.brlm | 10 | MISSING 8, WRONG_VALUE 2 |
| fin.cfo | 8 | WRONG_PAGE 4, WRONG_PERIOD 4 |
| issuer.registrar | 6 | WRONG_VALUE 6 |
| issue.type | 4 | MISSING 3, WRONG_VALUE 1 |
| issuer.legal_name | 3 | MISSING 3 |
| issue.ofs_shares | 2 | MISSING 1, WRONG_PAGE 1 |
| fin.contingent_liabilities | 1 | MISSING 1 |
| issue.fresh_issue_shares | 1 | MISSING 1 |

## Not correct (row level)

- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: issuer.legal_name STATIC = CONCEPTIA TECHNOLOGIES LIMITED: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: issue.type STATIC = 100% Book Built Issue: WRONG_VALUE
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: issuer.brlm STATIC = GYR Capital Advisors Private Limited: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: issuer.registrar STATIC = Integrated Registry Management Services Private Limited: WRONG_VALUE
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2026-03-31 = 1018.88: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2025-03-31 = 424.70: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2024-03-31 = 596.26: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.pat 2026-03-31 = 603.41: WRONG_VALUE
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.pat 2025-03-31 = 179.57: WRONG_VALUE
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.pat 2024-03-31 = 313.76: WRONG_VALUE
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.net_worth 2026-03-31 = 2127.34: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.net_worth 2025-03-31 = 1544.68: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.net_worth 2024-03-31 = 1362.46: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2026-03-31 = 8.57: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-03-31 = 2.55: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2024-03-31 = 4.46: MISSING
- ConceptiaTechnologies_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2026-03-31 = 1072.47: MISSING
- IflFinance_DRHP_SEBI.pdf: issuer.brlm STATIC = Aryaman Financial Services Limited: MISSING
- IflFinance_DRHP_SEBI.pdf: fin.eps_diluted 2026-03-31 = 2.55: MISSING
- IflFinance_DRHP_SEBI.pdf: fin.eps_diluted 2025-03-31 = 2.65: MISSING
- IflFinance_DRHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 1.84: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: issuer.brlm STATIC = Affinity Global Capital Market Private Limited: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2026-06-30 = 2746.97: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2026-03-31 = 7288.23: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2025-03-31 = 6783.76: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2024-03-31 = 5040.80: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2026-06-30 = 261.56: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2026-03-31 = 673.09: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2025-03-31 = 341.57: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2024-03-31 = 297.33: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.pat 2026-06-30 = 183.50: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.pat 2026-03-31 = 449.23: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.pat 2025-03-31 = 169.38: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.pat 2024-03-31 = 158.17: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2026-03-31 = 4.25: MISSING
- KkEmulsions_DRHP_NSE_Emerge.pdf: value shown on a blank field: issue.price_band_floor
- NexaDefenceIndia_DRHP_NSE_Emerge.pdf: issuer.legal_name STATIC = NEXA DEFENCE (I) LIMITED: MISSING
- NexaDefenceIndia_DRHP_NSE_Emerge.pdf: issue.type STATIC = 100% Book Built Issue: MISSING
- NexaDefenceIndia_DRHP_NSE_Emerge.pdf: issuer.brlm STATIC = Diggi Corporate Advisors Private Limited: MISSING
- NexaDefenceIndia_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2026-06-30 = 322.21: MISSING
- NexaDefenceIndia_DRHP_NSE_Emerge.pdf: fin.pat 2026-06-30 = 229.49: MISSING
- NexaDefenceIndia_DRHP_NSE_Emerge.pdf: fin.net_worth 2026-06-30 = 981.20: MISSING
- NexaDefenceIndia_DRHP_NSE_Emerge.pdf: value shown on a blank field: fin.revenue_from_operations[2026-03-31]
- QualianceInternational_DRHP_NSE_Emerge.pdf: issuer.legal_name STATIC = QUALIANCE INTERNATIONAL LIMITED: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: issue.type STATIC = 100% Book Built Issue: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: issuer.brlm STATIC = Hem Securities Limited: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: issuer.registrar STATIC = MUFG Intime India Private Limited: WRONG_VALUE
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2025-09-30 = 3846.24: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2025-03-31 = 5307.24: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2024-03-31 = 3722.94: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2023-03-31 = 3545.31: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2025-09-30 = 748.42: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2025-03-31 = 797.05: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2024-03-31 = 486.15: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2023-03-31 = 298.06: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.pat 2025-09-30 = 549.01: WRONG_PERIOD
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.pat 2025-03-31 = 489.85: WRONG_PERIOD
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.pat 2024-03-31 = 283.93: WRONG_PERIOD
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.pat 2023-03-31 = 157.85: WRONG_PERIOD
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.net_worth 2025-09-30 = 1931.26: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.net_worth 2025-03-31 = 1382.25: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.net_worth 2024-03-31 = 892.40: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.net_worth 2023-03-31 = -231.53: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-09-30 = 5.55: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-03-31 = 4.95: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2024-03-31 = 11.21: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2023-03-31 = 10.52: MISSING
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.cfo 2025-09-30 = -60.06: WRONG_PERIOD
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.cfo 2025-03-31 = -445.08: WRONG_PERIOD
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.cfo 2024-03-31 = 284.72: WRONG_PERIOD
- QualianceInternational_DRHP_NSE_Emerge.pdf: fin.cfo 2023-03-31 = 111.59: WRONG_PERIOD
- RenfraEnergyIndia_DRHP_SEBI.pdf: issuer.brlm STATIC = Unistone Capital Private Limited: MISSING
- RenfraEnergyIndia_DRHP_SEBI.pdf: issue.ofs_shares STATIC = 4794800: MISSING
- RenfraEnergyIndia_DRHP_SEBI.pdf: fin.eps_diluted 2026-03-31 = 9.51: MISSING
- RenfraEnergyIndia_DRHP_SEBI.pdf: fin.eps_diluted 2025-03-31 = 6.59: MISSING
- RenfraEnergyIndia_DRHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 2.63: MISSING
- RkbGlobal_DRHP_SEBI.pdf: issuer.brlm STATIC = Aryaman Financial Services Limited: WRONG_VALUE
- RkbGlobal_DRHP_SEBI.pdf: issuer.registrar STATIC = MUFG Intime India Private Limited: WRONG_VALUE
- RkbGlobal_DRHP_SEBI.pdf: fin.ebitda_disclosed 2025-09-30 = 187.13: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.ebitda_disclosed 2025-03-31 = 320.16: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.ebitda_disclosed 2024-03-31 = 320.09: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.ebitda_disclosed 2023-03-31 = 162.10: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.pat 2025-09-30 = 101.55: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.pat 2025-03-31 = 110.87: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.pat 2024-03-31 = 79.16: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.pat 2023-03-31 = 53.71: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.net_worth 2025-09-30 = 2124.92: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 2023.99: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.net_worth 2024-03-31 = 1452.33: MISSING
- RkbGlobal_DRHP_SEBI.pdf: fin.net_worth 2023-03-31 = 457.81: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: issuer.brlm STATIC = Gretex Corporate Services Limited: WRONG_VALUE
- SkyAlloysAndPower_DRHP_SEBI.pdf: issuer.registrar STATIC = MUFG Intime India Private Limited: WRONG_VALUE
- SkyAlloysAndPower_DRHP_SEBI.pdf: issue.fresh_issue_shares STATIC = 16084000: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: issue.ofs_shares STATIC = 1807000: WRONG_PAGE
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.ebitda_disclosed 2025-12-31 = 688.47: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.ebitda_disclosed 2025-03-31 = 1084.55: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.ebitda_disclosed 2024-03-31 = 892.43: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.ebitda_disclosed 2023-03-31 = 776.12: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.pat 2025-12-31 = 249.63: WRONG_PERIOD
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.pat 2025-03-31 = 529.54: WRONG_PERIOD
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.pat 2024-03-31 = 469.54: WRONG_PERIOD
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.pat 2023-03-31 = 375.98: WRONG_PERIOD
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.eps_diluted 2025-12-31 = 5.27: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.eps_diluted 2025-03-31 = 8.48: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 6.78: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.eps_diluted 2023-03-31 = 5.47: MISSING
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.cfo 2025-12-31 = 156.27: WRONG_PAGE
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.cfo 2025-03-31 = 50.96: WRONG_PAGE
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.cfo 2024-03-31 = 531.70: WRONG_PAGE
- SkyAlloysAndPower_DRHP_SEBI.pdf: fin.cfo 2023-03-31 = 525.47: WRONG_PAGE
- TrenzetInfra_DRHP_SEBI.pdf: issuer.brlm STATIC = Unistone Capital Private Limited: MISSING
- TrenzetInfra_DRHP_SEBI.pdf: issuer.registrar STATIC = Bigshare Services Private Limited: WRONG_VALUE
- TrenzetInfra_DRHP_SEBI.pdf: fin.revenue_from_operations 2025-09-30 = 15112.41: WRONG_PERIOD
- TrenzetInfra_DRHP_SEBI.pdf: fin.revenue_from_operations 2025-03-31 = 33341.18: WRONG_PERIOD
- TrenzetInfra_DRHP_SEBI.pdf: fin.revenue_from_operations 2024-03-31 = 30836.09: WRONG_PERIOD
- TrenzetInfra_DRHP_SEBI.pdf: fin.revenue_from_operations 2023-03-31 = 26946.89: WRONG_PERIOD
- TrenzetInfra_DRHP_SEBI.pdf: fin.pat 2025-09-30 = 1057.67: WRONG_PERIOD
- TrenzetInfra_DRHP_SEBI.pdf: fin.pat 2025-03-31 = 2695.26: WRONG_PERIOD
- TrenzetInfra_DRHP_SEBI.pdf: fin.pat 2024-03-31 = 1590.39: WRONG_PERIOD
- TrenzetInfra_DRHP_SEBI.pdf: fin.pat 2023-03-31 = 1277.59: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: issue.type STATIC = 100% Book Built Issue: MISSING
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: issuer.brlm STATIC = Getfive Advisors Private Limited: MISSING
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: issuer.registrar STATIC = Kfin Technologies Limited: WRONG_VALUE
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2026-03-31 = 3679.94: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2025-03-31 = 2504.86: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.revenue_from_operations 2024-03-31 = 2525.44: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2026-03-31 = 1084.49: MISSING
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2025-03-31 = 707.45: MISSING
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.ebitda_disclosed 2024-03-31 = 538.27: MISSING
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.pat 2026-03-31 = 197.10: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.pat 2025-03-31 = 147.97: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.pat 2024-03-31 = 45.48: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.net_worth 2026-03-31 = 2918.81: MISSING
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.net_worth 2025-03-31 = 2721.70: MISSING
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.net_worth 2024-03-31 = 2573.72: MISSING
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2026-03-31 = 1.22: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-03-31 = 0.92: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2024-03-31 = 0.28: WRONG_PERIOD
- VaibhavVyapaar_DRHP_NSE_Emerge.pdf: value shown on a blank field: issue.price_band_floor
