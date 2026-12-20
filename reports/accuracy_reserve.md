# Accuracy against verified answers: Reserve set (4 documents, scored once)

Set: Reserve set (4 documents, scored once). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| AlpineTexworld_RHP_SEBI.pdf | 23 | 20 | 0 | 0 | 0 | 0 | 3 | 87.0% | 100.0% | 0 |
| AtombergTechnologies_DRHP_SEBI.pdf | 24 | 16 | 0 | 2 | 1 | 0 | 5 | 66.7% | 84.2% | 0 |
| NationalStockExchange_DRHP_SEBI.pdf | 20 | 13 | 0 | 0 | 0 | 0 | 7 | 65.0% | 100.0% | 1 |
| RaysOfBelief_RHP_SEBI.pdf | 20 | 14 | 2 | 0 | 0 | 0 | 4 | 70.0% | 87.5% | 0 |
| **All (4 documents)** | 87 | 63 | 2 | 2 | 1 | 0 | 19 | **72.4%** | **92.6%** | 1 |

Wrong values shown in the asked slot: 4; of these, carrying a doubt flag: 0.

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.contingent_liabilities | 6 | MISSING 6 |
| fin.ebitda_disclosed | 6 | MISSING 6 |
| fin.pat | 3 | MISSING 2, WRONG_PERIOD 1 |
| fin.cfo | 3 | MISSING 3 |
| issuer.brlm | 2 | MISSING 1, WRONG_VALUE 1 |
| issue.fresh_issue_amount | 1 | WRONG_PAGE 1 |
| fin.eps_diluted | 1 | WRONG_PAGE 1 |
| issuer.registrar | 1 | WRONG_VALUE 1 |
| issue.fresh_shares | 1 | MISSING 1 |

## Not correct (row level)

- AlpineTexworld_RHP_SEBI.pdf: fin.contingent_liabilities 2026-03-31 = 684.59: MISSING
- AlpineTexworld_RHP_SEBI.pdf: fin.contingent_liabilities 2025-03-31 = 576.02: MISSING
- AlpineTexworld_RHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 470.35: MISSING
- AtombergTechnologies_DRHP_SEBI.pdf: issue.fresh_issue_amount STATIC = 4500.00: WRONG_PAGE
- AtombergTechnologies_DRHP_SEBI.pdf: fin.pat 2026-03-31 = -1488.81: MISSING
- AtombergTechnologies_DRHP_SEBI.pdf: fin.pat 2025-03-31 = -1174.05: MISSING
- AtombergTechnologies_DRHP_SEBI.pdf: fin.pat 2024-03-31 = -1990.80: WRONG_PERIOD
- AtombergTechnologies_DRHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = -11081.18: WRONG_PAGE
- AtombergTechnologies_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-03-31 = 9.28: MISSING
- AtombergTechnologies_DRHP_SEBI.pdf: fin.contingent_liabilities 2025-03-31 = 9.28: MISSING
- AtombergTechnologies_DRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 9.78: MISSING
- NationalStockExchange_DRHP_SEBI.pdf: issuer.brlm STATIC = Kotak Mahindra Capital Company Limited; JM Financial Limited; Morgan Stanley India Company Private Limited; Citigroup Global Markets India Private Limited; HSBC Securities and Capital Markets (India) Private Limited; J.P. Morgan India Private Limited; SBI Capital Markets Limited; Anand Rathi Advisors Limited; Avendus Capital Private Limited; Axis Capital Limited; DAM Capital Advisors Limited; Equirus Capital Limited; HDFC Bank Limited; ICICI Securities Limited; IDBI Capital Markets & Securities Limited; IIFL Capital Services Limited; Motilal Oswal Investment Advisors Limited; Nuvama Wealth Management Limited; Pantomath Capital Advisors Private Limited; 360 ONE WAM Limited: MISSING
- NationalStockExchange_DRHP_SEBI.pdf: fin.ebitda_disclosed 2026-03-31 = 145190.93: MISSING
- NationalStockExchange_DRHP_SEBI.pdf: fin.ebitda_disclosed 2025-03-31 = 160213.64: MISSING
- NationalStockExchange_DRHP_SEBI.pdf: fin.ebitda_disclosed 2024-03-31 = 116238.31: MISSING
- NationalStockExchange_DRHP_SEBI.pdf: fin.cfo 2026-03-31 = 238361.75: MISSING
- NationalStockExchange_DRHP_SEBI.pdf: fin.cfo 2025-03-31 = 40914.87: MISSING
- NationalStockExchange_DRHP_SEBI.pdf: fin.cfo 2024-03-31 = 297442.79: MISSING
- NationalStockExchange_DRHP_SEBI.pdf: value shown on a blank field: issue.fresh_issue_amount
- RaysOfBelief_RHP_SEBI.pdf: issuer.brlm STATIC = Mefcom Capital Markets Limited: WRONG_VALUE
- RaysOfBelief_RHP_SEBI.pdf: issuer.registrar STATIC = KFin Technologies Limited: WRONG_VALUE
- RaysOfBelief_RHP_SEBI.pdf: issue.fresh_shares STATIC = 5230000: MISSING
- RaysOfBelief_RHP_SEBI.pdf: fin.ebitda_disclosed 2026-03-31 = 119.11: MISSING
- RaysOfBelief_RHP_SEBI.pdf: fin.ebitda_disclosed 2025-03-31 = 30.17: MISSING
- RaysOfBelief_RHP_SEBI.pdf: fin.ebitda_disclosed 2024-03-31 = 14.91: MISSING
