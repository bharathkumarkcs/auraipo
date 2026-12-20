# Accuracy against verified answers: UNSEEN_W8

Set: UNSEEN_W8. Mode: deterministic (rules only). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| CarlsbergIndia_UDRHP_SEBI.pdf | 21 | 15 | 0 | 1 | 0 | 0 | 5 | 71.4% | 93.8% | 2 |
| MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf | 17 | 12 | 5 | 0 | 0 | 0 | 0 | 70.6% | 70.6% | 1 |
| NlcIndiaRenewables_DRHP_SEBI.pdf | 18 | 15 | 1 | 0 | 0 | 0 | 2 | 83.3% | 93.8% | 0 |
| RazorpaySoftware_UDRHP_SEBI.pdf | 14 | 13 | 1 | 0 | 0 | 0 | 0 | 92.9% | 92.9% | 0 |
| RediffComIndia_UDRHP_SEBI.pdf | 22 | 22 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 1 |
| SagarDefenceEngineering_UDRHP_SEBI.pdf | 10 | 10 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| SnvaTraveltech_UDRHP_SEBI.pdf | 16 | 16 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 1 |
| SouthEasternCoalfields_DRHP_SEBI.pdf | 26 | 22 | 0 | 0 | 0 | 0 | 4 | 84.6% | 100.0% | 1 |
| SwarajGreenPower_UDRHP_SEBI.pdf | 20 | 13 | 0 | 3 | 0 | 0 | 4 | 65.0% | 81.2% | 0 |
| **All (9 documents)** | 164 | 138 | 7 | 4 | 0 | 0 | 15 | **84.1%** | **92.6%** | 6 |

Wrong values shown in the asked slot: 11; of these, carrying a doubt flag: 4.

## Misses by field and type

| Field | Misses | Types |
|---|---|---|
| fin.contingent_liabilities | 11 | MISSING 10, WRONG_VALUE 1 |
| fin.net_worth | 9 | WRONG_PAGE 3, WRONG_VALUE 6 |
| fin.cfo | 4 | MISSING 4 |
| fin.eps_diluted | 2 | MISSING 1, WRONG_PAGE 1 |

## Not correct (row level)

- CarlsbergIndia_UDRHP_SEBI.pdf: fin.eps_diluted 2026-06-30 = 2.75: MISSING
- CarlsbergIndia_UDRHP_SEBI.pdf: fin.eps_diluted 2024-03-31 = 3.91: WRONG_PAGE
- CarlsbergIndia_UDRHP_SEBI.pdf: fin.cfo 2026-06-30 = 6071.22: MISSING
- CarlsbergIndia_UDRHP_SEBI.pdf: fin.cfo 2026-03-31 = 3011.53: MISSING
- CarlsbergIndia_UDRHP_SEBI.pdf: fin.cfo 2025-03-31 = 4820.55: MISSING
- CarlsbergIndia_UDRHP_SEBI.pdf: fin.cfo 2024-03-31 = 1670.53: MISSING
- CarlsbergIndia_UDRHP_SEBI.pdf: value shown on a blank field: issue.fresh_shares
- CarlsbergIndia_UDRHP_SEBI.pdf: value shown on a blank field: fin.contingent_liabilities
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.net_worth 2026-06-30 = 182324.36: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 148035.04: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.net_worth 2025-03-31 = 136062.90: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.net_worth 2024-03-31 = 133676.26: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-06-30 = 415817.93: WRONG_VALUE
- MaharashtraStateElectricityDistribution_DRHP_SEBI.pdf: value shown on a blank field: issue.ofs_shares
- NlcIndiaRenewables_DRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 31630.61: WRONG_VALUE
- NlcIndiaRenewables_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-09-30 = 8888.80: MISSING
- NlcIndiaRenewables_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-03-31 = 4600.30: MISSING
- RazorpaySoftware_UDRHP_SEBI.pdf: fin.net_worth 2026-03-31 = 28062.02: WRONG_VALUE
- RediffComIndia_UDRHP_SEBI.pdf: value shown on a blank field: issue.ofs_shares
- SnvaTraveltech_UDRHP_SEBI.pdf: value shown on a blank field: issue.fresh_shares
- SouthEasternCoalfields_DRHP_SEBI.pdf: fin.contingent_liabilities 2026-09-30 = 151642.70: MISSING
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
