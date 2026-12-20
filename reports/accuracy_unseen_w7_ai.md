# Accuracy against verified answers: UNSEEN_W7

Set: UNSEEN_W7. Mode: AI-assisted (AI fallback reader, code-verified). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| ChandraniPearls_DRHP_NSE_Emerge.pdf | 20 | 20 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 1 |
| EverbrandsIndia_DRHP_SEBI.pdf | 17 | 14 | 0 | 0 | 0 | 0 | 3 | 82.4% | 100.0% | 1 |
| LaxmiIndiaFinance_DRHP_SEBI.pdf | 20 | 20 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| MpSteelIndia_DRHP_SEBI.pdf | 20 | 18 | 0 | 0 | 0 | 0 | 2 | 90.0% | 100.0% | 0 |
| PramodiniMedicare_DRHP_NSE_Emerge.pdf | 22 | 22 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 1 |
| RacExtrusions_DRHP_NSE_Emerge.pdf | 22 | 16 | 1 | 0 | 0 | 0 | 5 | 72.7% | 94.1% | 0 |
| SvatantraMicrofin_DRHP_SEBI.pdf | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| TruhomeFinance_DRHP_SEBI.pdf | 17 | 17 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| UjinPharma_DRHP_SEBI.pdf | 20 | 20 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| VardaanBiotech_DRHP_SEBI.pdf | 19 | 19 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| **All (10 documents)** | 184 | 173 | 1 | 0 | 0 | 0 | 10 | **94.0%** | **99.4%** | 3 |

Wrong values shown in the asked slot: 1; of these, carrying a doubt flag: 0.

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.eps_diluted | 4 | MISSING 4 |
| fin.pat | 3 | MISSING 3 |
| fin.contingent_liabilities | 2 | MISSING 2 |
| issuer.legal_name | 1 | WRONG_VALUE 1 |
| issue.fresh_shares | 1 | MISSING 1 |

## Not correct (row level)

- ChandraniPearls_DRHP_NSE_Emerge.pdf: value shown on a blank field: issue.ofs_shares
- EverbrandsIndia_DRHP_SEBI.pdf: fin.pat 2026-03-31 = -581.92 | -577.36: MISSING
- EverbrandsIndia_DRHP_SEBI.pdf: fin.pat 2025-03-31 = -282.56 | -282.63: MISSING
- EverbrandsIndia_DRHP_SEBI.pdf: fin.pat 2024-03-31 = -166.71 | -184.37: MISSING
- EverbrandsIndia_DRHP_SEBI.pdf: value shown on a blank field: issue.ofs_shares
- MpSteelIndia_DRHP_SEBI.pdf: fin.contingent_liabilities 2025-03-31 = 196.85: MISSING
- MpSteelIndia_DRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 196.85: MISSING
- PramodiniMedicare_DRHP_NSE_Emerge.pdf: value shown on a blank field: fin.contingent_liabilities
- RacExtrusions_DRHP_NSE_Emerge.pdf: issuer.legal_name STATIC = RAC EXTRUSIONS LIMITED: WRONG_VALUE
- RacExtrusions_DRHP_NSE_Emerge.pdf: issue.fresh_shares STATIC = 5500000: MISSING
- RacExtrusions_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-12-31 = 5.67: MISSING
- RacExtrusions_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2025-03-31 = 2.83: MISSING
- RacExtrusions_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2024-03-31 = 1.43: MISSING
- RacExtrusions_DRHP_NSE_Emerge.pdf: fin.eps_diluted 2023-03-31 = 0.38: MISSING

## AI fallback reader (this run)

| Document | AI calls | Cache hits | Verified and added | Rejected by code | Cost (USD) |
|---|---|---|---|---|---|
| ChandraniPearls_DRHP_NSE_Emerge.pdf | 2 | 0 | 3 | 3 | 0.0034 |
| EverbrandsIndia_DRHP_SEBI.pdf | 3 | 0 | 1 | 3 | 0.0060 |
| LaxmiIndiaFinance_DRHP_SEBI.pdf | 3 | 0 | 0 | 6 | 0.0063 |
| MpSteelIndia_DRHP_SEBI.pdf | 5 | 0 | 6 | 2 | 0.0106 |
| PramodiniMedicare_DRHP_NSE_Emerge.pdf | 3 | 0 | 7 | 2 | 0.0065 |
| RacExtrusions_DRHP_NSE_Emerge.pdf | 3 | 0 | 0 | 5 | 0.0023 |
| SvatantraMicrofin_DRHP_SEBI.pdf | 7 | 0 | 4 | 3 | 0.0185 |
| TruhomeFinance_DRHP_SEBI.pdf | 4 | 0 | 5 | 1 | 0.0107 |
| UjinPharma_DRHP_SEBI.pdf | 4 | 0 | 0 | 10 | 0.0085 |
| VardaanBiotech_DRHP_SEBI.pdf | 5 | 0 | 9 | 0 | 0.0099 |

Total cost of new AI calls this run: 0.0828 USD; per document: 0.0083 USD (cached answers cost nothing).
Keyed rows where an AI-assisted value was shown: 11; correct: 11.
Every AI value is labelled AI_ASSISTED_VERIFIED for the reviewer; none is auto-approved.
