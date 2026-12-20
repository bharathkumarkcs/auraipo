# Accuracy against verified answers: UNSEEN_W7

Set: UNSEEN_W7. Mode: deterministic (rules only). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| ChandraniPearls_DRHP_NSE_Emerge.pdf | 20 | 17 | 0 | 0 | 0 | 0 | 3 | 85.0% | 100.0% | 1 |
| EverbrandsIndia_DRHP_SEBI.pdf | 17 | 14 | 0 | 0 | 0 | 0 | 3 | 82.4% | 100.0% | 1 |
| LaxmiIndiaFinance_DRHP_SEBI.pdf | 20 | 20 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| MpSteelIndia_DRHP_SEBI.pdf | 20 | 15 | 0 | 0 | 0 | 0 | 5 | 75.0% | 100.0% | 0 |
| PramodiniMedicare_DRHP_NSE_Emerge.pdf | 22 | 22 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| RacExtrusions_DRHP_NSE_Emerge.pdf | 22 | 16 | 1 | 0 | 0 | 0 | 5 | 72.7% | 94.1% | 0 |
| SvatantraMicrofin_DRHP_SEBI.pdf | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| TruhomeFinance_DRHP_SEBI.pdf | 17 | 17 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| UjinPharma_DRHP_SEBI.pdf | 20 | 20 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| VardaanBiotech_DRHP_SEBI.pdf | 19 | 19 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| **All (10 documents)** | 184 | 167 | 1 | 0 | 0 | 0 | 16 | **90.8%** | **99.4%** | 2 |

Wrong values shown in the asked slot: 1; of these, carrying a doubt flag: 0.

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.contingent_liabilities | 5 | MISSING 5 |
| fin.eps_diluted | 4 | MISSING 4 |
| fin.pat | 3 | MISSING 3 |
| fin.cfo | 3 | MISSING 3 |
| issuer.legal_name | 1 | WRONG_VALUE 1 |
| issue.fresh_shares | 1 | MISSING 1 |

## Not correct (row level)

- ChandraniPearls_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2026-03-31 = 187.01: MISSING
- ChandraniPearls_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2025-03-31 = 187.01: MISSING
- ChandraniPearls_DRHP_NSE_Emerge.pdf: fin.contingent_liabilities 2024-03-31 = 187.01: MISSING
- ChandraniPearls_DRHP_NSE_Emerge.pdf: value shown on a blank field: issue.ofs_shares
- EverbrandsIndia_DRHP_SEBI.pdf: fin.pat 2026-03-31 = -581.92 | -577.36: MISSING
- EverbrandsIndia_DRHP_SEBI.pdf: fin.pat 2025-03-31 = -282.56 | -282.63: MISSING
- EverbrandsIndia_DRHP_SEBI.pdf: fin.pat 2024-03-31 = -166.71 | -184.37: MISSING
- EverbrandsIndia_DRHP_SEBI.pdf: value shown on a blank field: issue.ofs_shares
- MpSteelIndia_DRHP_SEBI.pdf: fin.cfo 2026-03-31 = 98.15: MISSING
- MpSteelIndia_DRHP_SEBI.pdf: fin.cfo 2025-03-31 = 225.31: MISSING
- MpSteelIndia_DRHP_SEBI.pdf: fin.cfo 2024-03-31 = 200.20: MISSING
- MpSteelIndia_DRHP_SEBI.pdf: fin.contingent_liabilities 2025-03-31 = 196.85: MISSING
- MpSteelIndia_DRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 196.85: MISSING
- RacExtrusions_DRHP_NSE_Emerge.pdf: issuer.legal_name STATIC = RAC EXTRUSIONS LIMITED: WRONG_VALUE
- RacExtrusions_DRHP_NSE_Emerge.pdf: issue.fresh_shares STATIC = 5500000: MISSING
- RacExtrusions_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-12-31 = 5.67: MISSING
- RacExtrusions_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-03-31 = 2.83: MISSING
- RacExtrusions_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2024-03-31 = 1.43: MISSING
- RacExtrusions_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2023-03-31 = 0.38: MISSING
