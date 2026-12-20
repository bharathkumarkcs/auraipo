# Accuracy against verified answers: UNSEEN_W8

Set: UNSEEN_W8. Mode: AI-assisted (AI fallback reader, code-verified). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| CarlsbergIndia_UDRHP_SEBI.pdf | 21 | 18 | 0 | 1 | 0 | 0 | 2 | 85.7% | 94.7% | 2 |
| MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf | 17 | 12 | 5 | 0 | 0 | 0 | 0 | 70.6% | 70.6% | 1 |
| NlcIndiaRenewables_DRHP_SEBI.pdf | 18 | 16 | 1 | 0 | 0 | 0 | 1 | 88.9% | 94.1% | 0 |
| RazorpaySoftware_UDRHP_SEBI.pdf | 14 | 13 | 1 | 0 | 0 | 0 | 0 | 92.9% | 92.9% | 1 |
| RediffComIndia_UDRHP_SEBI.pdf | 22 | 22 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 1 |
| SagarDefenceEngineering_UDRHP_SEBI.pdf | 10 | 10 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| SnvaTraveltech_UDRHP_SEBI.pdf | 16 | 16 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 1 |
| SouthEasternCoalfields_DRHP_SEBI.pdf | 26 | 23 | 0 | 0 | 0 | 0 | 3 | 88.5% | 100.0% | 1 |
| SwarajGreenPower_UDRHP_SEBI.pdf | 20 | 13 | 0 | 3 | 0 | 0 | 4 | 65.0% | 81.2% | 0 |
| **All (9 documents)** | 164 | 143 | 7 | 4 | 0 | 0 | 10 | **87.2%** | **92.9%** | 7 |

Wrong values shown in the asked slot: 11; of these, carrying a doubt flag: 4.

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.net_worth | 9 | WRONG_PAGE 3, WRONG_VALUE 6 |
| fin.contingent_liabilities | 9 | MISSING 8, WRONG_VALUE 1 |
| fin.eps_diluted | 2 | MISSING 1, WRONG_PAGE 1 |
| fin.cfo | 1 | MISSING 1 |

## Not correct (row level)

- CarlsbergIndia_UDRHP_SEBI.pdf: fin.eps_diluted 2026-06-30 = 2.75: MISSING
- CarlsbergIndia_UDRHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 3.91: WRONG_PAGE
- CarlsbergIndia_UDRHP_SEBI.pdf: fin.cfo 2026-06-30 = 6071.22: MISSING
- CarlsbergIndia_UDRHP_SEBI.pdf: value shown on a blank field: issue.fresh_shares
- CarlsbergIndia_UDRHP_SEBI.pdf: value shown on a blank field: fin.contingent_liabilities
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.net_worth 2026-06-30 = 182324.36: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 148035.04: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 136062.90: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.net_worth 2024-03-31 = 133676.26: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-06-30 = 415817.93: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: value shown on a blank field: issue.ofs_shares
- NlcIndiaRenewables_DRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 31630.61: WRONG_VALUE
- NlcIndiaRenewables_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-03-31 = 4600.30: MISSING
- RazorpaySoftware_UDRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 28062.02: WRONG_VALUE
- RazorpaySoftware_UDRHP_SEBI.pdf: value shown on a blank field: fin.contingent_liabilities
- RediffComIndia_UDRHP_SEBI.pdf: value shown on a blank field: issue.ofs_shares
- SnvaTraveltech_UDRHP_SEBI.pdf: value shown on a blank field: issue.fresh_shares
- SouthEasternCoalfields_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-03-31 = 118246.50: MISSING
- SouthEasternCoalfields_DRHP_SEBI.pdf: fin.contingent_liabilities 2025-03-31 = 121905.70: MISSING
- SouthEasternCoalfields_DRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 129178.80: MISSING
- SouthEasternCoalfields_DRHP_SEBI.pdf: value shown on a blank field: issue.fresh_shares
- SwarajGreenPower_UDRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 2651.99: WRONG_PAGE
- SwarajGreenPower_UDRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 2346.70: WRONG_PAGE
- SwarajGreenPower_UDRHP_SEBI.pdf: fin.net_worth 2024-03-31 = 2147.01: WRONG_PAGE
- SwarajGreenPower_UDRHP_SEBI.pdf: fin.contingent_liabilities 2026-06-30 = 887.23: MISSING
- SwarajGreenPower_UDRHP_SEBI.pdf: fin.contingent_liabilities 2026-03-31 = 860.80: MISSING
- SwarajGreenPower_UDRHP_SEBI.pdf: fin.contingent_liabilities 2025-03-31 = 929.84: MISSING
- SwarajGreenPower_UDRHP_SEBI.pdf: fin.contingent_liabilities 2024-03-31 = 783.60: MISSING

## AI fallback reader (this run)

| Document | AI calls | Cache hits | Verified and added | Rejected by code | Cost (USD) |
|---|---|---|---|---|---|
| CarlsbergIndia_UDRHP_SEBI.pdf | 4 | 0 | 3 | 17 | 0.0121 |
| MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf | 4 | 0 | 2 | 4 | 0.0115 |
| NlcIndiaRenewables_DRHP_SEBI.pdf | 8 | 0 | 7 | 17 | 0.0223 |
| RazorpaySoftware_UDRHP_SEBI.pdf | 7 | 0 | 1 | 31 | 0.0206 |
| RediffComIndia_UDRHP_SEBI.pdf | 2 | 0 | 1 | 0 | 0.0039 |
| SagarDefenceEngineering_UDRHP_SEBI.pdf | 4 | 0 | 4 | 1 | 0.0109 |
| SnvaTraveltech_UDRHP_SEBI.pdf | 2 | 0 | 0 | 2 | 0.0035 |
| SouthEasternCoalfields_DRHP_SEBI.pdf | 3 | 0 | 1 | 11 | 0.0078 |
| SwarajGreenPower_UDRHP_SEBI.pdf | 4 | 0 | 0 | 8 | 0.0087 |

Total cost of new AI calls this run: 0.1014 USD; per document: 0.0113 USD (cached answers cost nothing).
Keyed rows where an AI-assisted value was shown: 7; correct: 7.
Every AI value is labelled AI_ASSISTED_VERIFIED for the reviewer; none is auto-approved.
