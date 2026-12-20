# Accuracy against verified answers: sealed hold-out

Set: sealed hold-out. Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| AnchorOffshoreServices_DRHP_SEBI.pdf | 21 | 20 | 0 | 0 | 0 | 0 | 1 | 95.2% | 100.0% | 0 |
| CredentConnectNCare_DRHP_NSE_Emerge.pdf | 27 | 20 | 0 | 0 | 3 | 0 | 4 | 74.1% | 87.0% | 0 |
| GermanGreenSteelAndPower_RHP_SEBI.pdf | 14 | 13 | 1 | 0 | 0 | 0 | 0 | 92.9% | 92.9% | 0 |
| Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf | 14 | 6 | 2 | 3 | 0 | 0 | 3 | 42.9% | 54.5% | 0 |
| MolbioDiagnostics_RHP_SEBI.pdf | 13 | 9 | 0 | 0 | 0 | 0 | 4 | 69.2% | 100.0% | 0 |
| RavitaEngineeringServices_DRHP_NSE_Emerge.pdf | 20 | 19 | 0 | 0 | 0 | 0 | 1 | 95.0% | 100.0% | 1 |
| SedemacMechatronics_RHP_ICICI_Securities_LM.pdf | 22 | 22 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| SritIndia_DRHP_SEBI.pdf | 23 | 23 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| SwidRenewables_DRHP_NSE_Emerge.pdf | 21 | 20 | 0 | 0 | 0 | 0 | 1 | 95.2% | 100.0% | 0 |
| VardhmanAirportSolutions_DRHP_NSE_Emerge.pdf | 18 | 17 | 0 | 0 | 0 | 0 | 1 | 94.4% | 100.0% | 0 |
| **All (10 documents)** | 193 | 169 | 3 | 3 | 3 | 0 | 15 | **87.6%** | **94.9%** | 1 |

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.eps_diluted | 10 | MISSING 8, WRONG_VALUE 2 |
| fin.contingent_liabilities | 3 | MISSING 3 |
| fin.cfo | 3 | WRONG_PERIOD 3 |
| fin.pat | 3 | WRONG_PAGE 3 |
| issuer.legal_name | 2 | MISSING 2 |
| issue.fresh_issue_amount | 2 | MISSING 2 |
| issuer.brlm | 1 | WRONG_VALUE 1 |

## Not correct (row level)

- AnchorOffshoreServices_DRHP_SEBI.pdf: fin.contingent_liabilities STATIC = 44.21: MISSING
- CredentConnectNCare_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-09-30 = 7.46: MISSING
- CredentConnectNCare_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-03-31 = 2.20: MISSING
- CredentConnectNCare_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2024-03-31 = 2.61: MISSING
- CredentConnectNCare_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2023-03-31 = 2.65: MISSING
- CredentConnectNCare_DRHP_NSE_Emerge.pdf: fin.cfo 2025-03-31 = 548.10: WRONG_PERIOD
- CredentConnectNCare_DRHP_NSE_Emerge.pdf: fin.cfo 2024-03-31 = 80.93: WRONG_PERIOD
- CredentConnectNCare_DRHP_NSE_Emerge.pdf: fin.cfo 2023-03-31 = 8.19: WRONG_PERIOD
- GermanGreenSteelAndPower_RHP_SEBI.pdf: issuer.brlm STATIC = Systematix Corporate Services Limited: WRONG_VALUE
- Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf: issuer.legal_name STATIC = HARIT INDUSTRIES LIMITED: MISSING
- Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf: issue.fresh_issue_amount STATIC = 7000.00: MISSING
- Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf: fin.pat 2025-03-31 = 1211.43: WRONG_PAGE
- Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf: fin.pat 2024-03-31 = 734.70: WRONG_PAGE
- Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf: fin.pat 2023-03-31 = 784.53: WRONG_PAGE
- Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf: fin.eps_diluted 2025-03-31 = 8.65: MISSING
- Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf: fin.eps_diluted 2024-03-31 = 5.25: WRONG_VALUE
- Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf: fin.eps_diluted 2023-03-31 = 5.60: WRONG_VALUE
- MolbioDiagnostics_RHP_SEBI.pdf: issue.fresh_issue_amount STATIC = 2000: MISSING
- MolbioDiagnostics_RHP_SEBI.pdf: fin.eps_diluted 2026-03-31 = 14.77: MISSING
- MolbioDiagnostics_RHP_SEBI.pdf: fin.eps_diluted 2025-03-31 = 12.87: MISSING
- MolbioDiagnostics_RHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 9.04: MISSING
- RavitaEngineeringServices_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities STATIC = 17.04: MISSING
- RavitaEngineeringServices_DRHP_NSE_Emerge.pdf: value shown on a blank field: issue.price_band_floor
- SwidRenewables_DRHP_NSE_Emerge.pdf: issuer.legal_name STATIC = SWID RENEWABLES LIMITED: MISSING
- VardhmanAirportSolutions_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities STATIC = 844.25: MISSING

## What this report is (added after the single scoring run; the table above is unchanged)

- The sealed hold-out was scored **once**, after the rules were frozen. Nothing was re-tuned after
  seeing it, and nothing may be: any later rule change burns this set.
- The answer key is an AI review, not a bank person. The count is keyed rows only (not all 25
  fields). Blank and not-in-type fields are recorded separately.
- The set holds nine documents that no rule was written or fixed against, plus one older hold-out
  document (Harit) that was scored in an earlier wave, so it is no longer unseen. **The real unseen
  number leaves Harit out:**

| Set | Documents | Rows | Correct | Wrong value | Wrong period | Wrong page | Missing | Recall | Precision |
|---|---|---|---|---|---|---|---|---|---|
| **Unseen (9 new documents)** | 9 | 179 | 163 | 1 | 3 | 0 | 12 | **91.1%** | **97.6%** |
| Harit (seen before) | 1 | 14 | 6 | 2 | 0 | 3 | 3 | 42.9% | 54.5% |
| Table above (all 10) | 10 | 193 | 169 | 3 | 3 | 3 | 15 | 87.6% | 94.9% |

**The 95% accuracy target is not met on unseen documents** (91.1% of keyed rows read correctly,
97.6% of the values shown were right). Train is 100.0% and DEV 98.9%, both measured on documents
the rules were fixed against, so those two are not evidence for unseen documents.

## Causes of the misses on the nine unseen documents, by type

| Cause type | Rows | Types | Note |
|---|---|---|---|
| Diluted earnings per share not read | 7 | MISSING 7 | two documents; the EPS rows sit in a layout the reader does not map |
| Contingent liabilities not read | 3 | MISSING 3 | three documents; printed in a note or under a label the rules do not know |
| Cash flow from operations given to the wrong year | 3 | WRONG_PERIOD 3 | one document; a value is shown against a different year, which is the most harmful kind |
| Company name or fresh-issue amount not read | 2 | MISSING 2 | cover wording not covered |
| Lead manager list differs | 1 | WRONG_VALUE 1 | the reader gave a different set of names |
| A value shown for a blank field | 1 | shown on blank | a price band printed on a draft prospectus |

Nothing here was tuned against. The next step, for whoever continues, is a new DEV round on
these cause types, then a new, still-sealed set; this set cannot be used for that.
