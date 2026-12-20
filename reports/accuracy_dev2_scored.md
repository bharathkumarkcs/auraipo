# Accuracy against verified answers: DEV2

Set: DEV2. Mode: deterministic (rules only). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| AdityaCreativeOrnaments_DRHP_SEBI.pdf | 23 | 15 | 2 | 0 | 2 | 0 | 4 | 65.2% | 78.9% | 0 |
| AirproTechnology_DRHP_SEBI.pdf | 22 | 22 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| BajajHousingFinance_DRHP_SEBI.pdf | 22 | 17 | 0 | 1 | 0 | 0 | 4 | 77.3% | 94.4% | 0 |
| CapitalSmallFinanceBank_RHP_SEBI.pdf | 23 | 22 | 0 | 0 | 0 | 0 | 1 | 95.7% | 100.0% | 0 |
| EcoFuelSystems_RHP_SEBI.pdf | 21 | 21 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| GovindahNutrition_DRHP_SEBI.pdf | 19 | 19 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| PennarEBS_DRHP_SEBI.pdf | 20 | 12 | 4 | 0 | 2 | 0 | 2 | 60.0% | 66.7% | 0 |
| ShreeBalajeeTapes_DRHP_SEBI.pdf | 24 | 24 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| VeritasFinance_RHP_SEBI.pdf | 26 | 26 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| YogirajPowertech_DRHP_SEBI.pdf | 25 | 25 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| **All (10 documents)** | 225 | 203 | 6 | 1 | 4 | 0 | 11 | **90.2%** | **94.9%** | 0 |

Wrong values shown in the asked slot: 7; of these, carrying a doubt flag: 3.

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.revenue_from_operations | 5 | WRONG_PERIOD 2, WRONG_VALUE 3 |
| fin.eps_diluted | 5 | MISSING 4, WRONG_VALUE 1 |
| fin.pat | 3 | WRONG_PERIOD 1, WRONG_VALUE 2 |
| fin.ebitda_disclosed | 3 | MISSING 3 |
| fin.contingent_liabilities | 2 | MISSING 2 |
| issue.total_size_gross | 1 | WRONG_PAGE 1 |
| issuer.legal_name | 1 | MISSING 1 |
| issue.fresh_issue_amount | 1 | MISSING 1 |
| fin.cfo | 1 | WRONG_PERIOD 1 |

## Not correct (row level)

- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.revenue_from_operations 2025-03-31 = 7056.92: WRONG_PERIOD
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.revenue_from_operations 2024-03-31 = 5799.57: WRONG_PERIOD
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.pat 2025-03-31 = 800.06: WRONG_VALUE
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.pat 2024-03-31 = 252.61: WRONG_VALUE
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.eps_diluted 2026-09-30 = 6.74: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.eps_diluted 2026-03-31 = 9.91: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.eps_diluted 2025-03-31 = 6.69: MISSING
- AdityaCreativeOrnaments_DRHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 2.34: MISSING
- BajajHousingFinance_DRHP_SEBI.pdf: issue.total_size_gross STATIC = 70000.0: WRONG_PAGE
- BajajHousingFinance_DRHP_SEBI.pdf: fin.ebitda_disclosed 2024-03-31 = 68935.3: MISSING
- BajajHousingFinance_DRHP_SEBI.pdf: fin.ebitda_disclosed 2023-03-31 = 49447.8: MISSING
- BajajHousingFinance_DRHP_SEBI.pdf: fin.ebitda_disclosed 2022-03-31 = 31409.3: MISSING
- BajajHousingFinance_DRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 47.3: MISSING
- CapitalSmallFinanceBank_RHP_SEBI.pdf: fin.contingent_liabilities 2023-09-30 = 529.18: MISSING
- PennarEBS_DRHP_SEBI.pdf: issuer.legal_name STATIC = PENNAR ENGINEERED BUILDING SYSTEMS LIMITED: MISSING
- PennarEBS_DRHP_SEBI.pdf: issue.fresh_issue_amount STATIC = 580: MISSING
- PennarEBS_DRHP_SEBI.pdf: fin.revenue_from_operations 2014-11-30 = 2353.95: WRONG_VALUE
- PennarEBS_DRHP_SEBI.pdf: fin.revenue_from_operations 2013-03-31 = 2869.95: WRONG_VALUE
- PennarEBS_DRHP_SEBI.pdf: fin.revenue_from_operations 2012-03-31 = 2458.55: WRONG_VALUE
- PennarEBS_DRHP_SEBI.pdf: fin.pat 2014-03-31 = 181.86: WRONG_PERIOD
- PennarEBS_DRHP_SEBI.pdf: fin.eps_diluted 2014-03-31 = 6.03: WRONG_VALUE
- PennarEBS_DRHP_SEBI.pdf: fin.cfo 2014-03-31 = 190.13: WRONG_PERIOD
