# Accuracy against verified answers: wave-5 sealed set (scored once)

Set: wave-5 sealed set (scored once). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| AdityaCreativeOrnaments_DRHP_SEBI.pdf | 23 | 10 | 0 | 0 | 4 | 0 | 9 | 43.5% | 71.4% | 0 |
| AirproTechnology_DRHP_SEBI.pdf | 22 | 16 | 0 | 0 | 0 | 0 | 6 | 72.7% | 100.0% | 0 |
| BajajHousingFinance_DRHP_SEBI.pdf | 22 | 16 | 2 | 1 | 0 | 0 | 3 | 72.7% | 84.2% | 0 |
| CapitalSmallFinanceBank_RHP_SEBI.pdf | 23 | 22 | 0 | 0 | 0 | 0 | 1 | 95.7% | 100.0% | 0 |
| EcoFuelSystems_RHP_SEBI.pdf | 21 | 20 | 0 | 0 | 1 | 0 | 0 | 95.2% | 95.2% | 0 |
| GovindahNutrition_DRHP_SEBI.pdf | 19 | 14 | 1 | 0 | 3 | 0 | 1 | 73.7% | 77.8% | 0 |
| PennarEBS_DRHP_SEBI.pdf | 20 | 11 | 4 | 0 | 2 | 0 | 3 | 55.0% | 64.7% | 0 |
| ShreeBalajeeTapes_DRHP_SEBI.pdf | 24 | 18 | 3 | 0 | 0 | 2 | 1 | 75.0% | 78.3% | 0 |
| VeritasFinance_RHP_SEBI.pdf | 26 | 2 | 0 | 1 | 0 | 0 | 23 | 7.7% | 66.7% | 0 |
| YogirajPowertech_DRHP_SEBI.pdf | 25 | 15 | 5 | 0 | 1 | 0 | 4 | 60.0% | 71.4% | 0 |
| **All (10 documents)** | 225 | 144 | 15 | 2 | 11 | 2 | 51 | **64.0%** | **82.8%** | 0 |

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.net_worth | 11 | MISSING 4, WRONG_PERIOD 1, WRONG_VALUE 6 |
| fin.revenue_from_operations | 10 | MISSING 5, WRONG_PERIOD 2, WRONG_VALUE 3 |
| fin.eps_diluted | 9 | MISSING 5, WRONG_PAGE 1, WRONG_VALUE 3 |
| fin.pat | 7 | MISSING 4, WRONG_PERIOD 3 |
| fin.ebitda_disclosed | 7 | MISSING 7 |
| fin.contingent_liabilities | 6 | MISSING 5, WRONG_VALUE 1 |
| fin.cfo | 6 | WRONG_PERIOD 5, WRONG_VALUE 1 |
| issue.fresh_issue_amount | 5 | MISSING 4, WRONG_SCALE_SIGN 1 |
| issue.fresh_shares | 4 | MISSING 4 |
| issue.type | 4 | MISSING 4 |
| issue.total_size_gross | 4 | MISSING 2, WRONG_PAGE 1, WRONG_SCALE_SIGN 1 |
| issuer.legal_name | 3 | MISSING 3 |
| issue.ofs_shares | 2 | MISSING 2 |
| issuer.brlm | 2 | MISSING 1, WRONG_VALUE 1 |
| issuer.registrar | 1 | MISSING 1 |

## Not correct (row level)

- AdityaCreativeOrnaments_DRHP_SEBI.pdf: issue.fresh_shares STATIC = 5196000: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.revenue_from_operations 2025-03-31 = 7056.92: WRONG_PERIOD
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.revenue_from_operations 2024-03-31 = 5799.57: WRONG_PERIOD
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.pat 2025-03-31 = 800.06: WRONG_PERIOD
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.pat 2024-03-31 = 252.61: WRONG_PERIOD
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.eps_diluted 2026-09-30 = 6.74: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.eps_diluted 2026-03-31 = 9.91: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.eps_diluted 2025-03-31 = 6.69: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 2.34: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-09-30 = 52.32: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-03-31 = 257.49: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.contingent_liabilities 2025-03-31 = 205.17: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 205.17: MISSING
- AirproTechnology_DRHP_SEBI.pdf: issuer.legal_name STATIC = AIRPRO TECHNOLOGY INDIA LIMITED: MISSING
- AirproTechnology_DRHP_SEBI.pdf: issue.type STATIC = 100% Fixed Price Offer: MISSING
- AirproTechnology_DRHP_SEBI.pdf: issue.fresh_shares STATIC = 2920000: MISSING
- AirproTechnology_DRHP_SEBI.pdf: issue.ofs_shares STATIC = 680000: MISSING
- AirproTechnology_DRHP_SEBI.pdf: issue.fresh_issue_amount STATIC = 2890.80: MISSING
- AirproTechnology_DRHP_SEBI.pdf: issue.total_size_gross STATIC = 3564.00: MISSING
- BajajHousingFinance_DRHP_SEBI.pdf: issuer.brlm STATIC = Kotak Mahindra Capital Company Limited; BofA Securities India Limited; Axis Capital Limited; Goldman Sachs (India) Securities Private Limited; SBI Capital Markets Limited; JM Financial Limited; IIFL Securities Limited: WRONG_VALUE
- BajajHousingFinance_DRHP_SEBI.pdf: issue.total_size_gross STATIC = 70000.0: WRONG_PAGE
- BajajHousingFinance_DRHP_SEBI.pdf: fin.ebitda_disclosed 2024-03-31 = 68935.3: MISSING
- BajajHousingFinance_DRHP_SEBI.pdf: fin.ebitda_disclosed 2023-03-31 = 49447.8: MISSING
- BajajHousingFinance_DRHP_SEBI.pdf: fin.ebitda_disclosed 2022-03-31 = 31409.3: MISSING
- BajajHousingFinance_DRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 47.3: WRONG_VALUE
- CapitalSmallFinanceBank_RHP_SEBI.pdf: fin.contingent_liabilities 2023-09-30 = 529.18: MISSING
- EcoFuelSystems_RHP_SEBI.pdf: fin.cfo 2026-03-31 = -1354.91: WRONG_PERIOD
- GovindahNutrition_DRHP_SEBI.pdf: issue.fresh_shares STATIC = 4049600: MISSING
- GovindahNutrition_DRHP_SEBI.pdf: fin.cfo 2026-06-30 = 167.51: WRONG_VALUE
- GovindahNutrition_DRHP_SEBI.pdf: fin.cfo 2026-03-31 = -1390.72: WRONG_PERIOD
- GovindahNutrition_DRHP_SEBI.pdf: fin.cfo 2025-03-31 = -8.10: WRONG_PERIOD
- GovindahNutrition_DRHP_SEBI.pdf: fin.cfo 2024-03-31 = -196.72: WRONG_PERIOD
- PennarEBS_DRHP_SEBI.pdf: issuer.legal_name STATIC = PENNAR ENGINEERED BUILDING SYSTEMS LIMITED: MISSING
- PennarEBS_DRHP_SEBI.pdf: issue.fresh_issue_amount STATIC = 580: MISSING
- PennarEBS_DRHP_SEBI.pdf: fin.revenue_from_operations 2014-11-30 = 2353.95: WRONG_VALUE
- PennarEBS_DRHP_SEBI.pdf: fin.revenue_from_operations 2014-03-31 = 3643.29: MISSING
- PennarEBS_DRHP_SEBI.pdf: fin.revenue_from_operations 2013-03-31 = 2869.95: WRONG_VALUE
- PennarEBS_DRHP_SEBI.pdf: fin.revenue_from_operations 2012-03-31 = 2458.55: WRONG_VALUE
- PennarEBS_DRHP_SEBI.pdf: fin.pat 2014-03-31 = 181.86: WRONG_PERIOD
- PennarEBS_DRHP_SEBI.pdf: fin.eps_diluted 2014-03-31 = 6.03: WRONG_VALUE
- PennarEBS_DRHP_SEBI.pdf: fin.cfo 2014-03-31 = 190.13: WRONG_PERIOD
- ShreeBalajeeTapes_DRHP_SEBI.pdf: issue.type STATIC = 100% Fixed Price Issue: MISSING
- ShreeBalajeeTapes_DRHP_SEBI.pdf: issue.fresh_issue_amount STATIC = 1653.91: WRONG_SCALE_SIGN
- ShreeBalajeeTapes_DRHP_SEBI.pdf: issue.total_size_gross STATIC = 1653.91: WRONG_SCALE_SIGN
- ShreeBalajeeTapes_DRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 681.78 | 714.78: WRONG_VALUE
- ShreeBalajeeTapes_DRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 402.25: WRONG_VALUE
- ShreeBalajeeTapes_DRHP_SEBI.pdf: fin.net_worth 2024-03-31 = 329.32: WRONG_VALUE
- VeritasFinance_RHP_SEBI.pdf: issuer.legal_name STATIC = VERITAS FINANCE LIMITED: MISSING
- VeritasFinance_RHP_SEBI.pdf: issue.type STATIC = 100% Book Built Offer: MISSING
- VeritasFinance_RHP_SEBI.pdf: issuer.brlm STATIC = ICICI Securities Limited; IIFL Capital Services Limited; JM Financial Limited; SBI Capital Markets Limited: MISSING
- VeritasFinance_RHP_SEBI.pdf: issuer.registrar STATIC = KFin Technologies Limited: MISSING
- VeritasFinance_RHP_SEBI.pdf: issue.fresh_issue_amount STATIC = 9000.00: MISSING
- VeritasFinance_RHP_SEBI.pdf: issue.ofs_shares STATIC = 8078966: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.revenue_from_operations 2026-09-30 = 10939.30: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.revenue_from_operations 2026-03-31 = 18442.11: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.revenue_from_operations 2025-03-31 = 15506.79: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.revenue_from_operations 2024-03-31 = 11112.03: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.pat 2026-09-30 = 2091.81: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.pat 2026-03-31 = 3303.95: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.pat 2025-03-31 = 2951.12: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.pat 2024-03-31 = 2450.52: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.net_worth 2026-09-30 = 33367.08: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.net_worth 2026-03-31 = 31276.62: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.net_worth 2025-03-31 = 27831.75: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.net_worth 2024-03-31 = 23295.54: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.ebitda_disclosed 2026-09-30 = 6474.52: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.ebitda_disclosed 2026-03-31 = 10464.47: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.ebitda_disclosed 2025-03-31 = 9003.10: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.ebitda_disclosed 2024-03-31 = 6609.43: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.eps_diluted 2026-09-30 = 15.85: MISSING
- VeritasFinance_RHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 18.86: WRONG_PAGE
- YogirajPowertech_DRHP_SEBI.pdf: issue.type STATIC = Fixed Price Issue: MISSING
- YogirajPowertech_DRHP_SEBI.pdf: issue.fresh_shares STATIC = 6510400: MISSING
- YogirajPowertech_DRHP_SEBI.pdf: issue.fresh_issue_amount STATIC = 5273.42: MISSING
- YogirajPowertech_DRHP_SEBI.pdf: issue.total_size_gross STATIC = 5273.42: MISSING
- YogirajPowertech_DRHP_SEBI.pdf: fin.net_worth 2026-09-30 = 4515.60: WRONG_VALUE
- YogirajPowertech_DRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 4204.81: WRONG_VALUE
- YogirajPowertech_DRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 3063.96: WRONG_VALUE
- YogirajPowertech_DRHP_SEBI.pdf: fin.net_worth 2024-03-31 = 2256.57: WRONG_PERIOD
- YogirajPowertech_DRHP_SEBI.pdf: fin.eps_diluted 2025-03-31 = 57.08 | 5.19: WRONG_VALUE
- YogirajPowertech_DRHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 18.91 | 1.72: WRONG_VALUE
