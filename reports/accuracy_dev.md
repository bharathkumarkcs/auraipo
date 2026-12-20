# Accuracy against verified answers: DEV

Set: DEV. Mode: deterministic (rules only). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| ConceptiaTechnologies_DRHP_NSE_Emerge.pdf | 20 | 20 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| IflFinance_DRHP_SEBI.pdf | 16 | 16 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| KkEmulsions_DRHP_NSE_Emerge.pdf | 15 | 15 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| NexaDefenceIndia_DRHP_NSE_Emerge.pdf | 7 | 7 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 1 |
| QualianceInternational_DRHP_NSE_Emerge.pdf | 28 | 28 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| RenfraEnergyIndia_DRHP_SEBI.pdf | 13 | 13 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| RkbGlobal_DRHP_SEBI.pdf | 27 | 27 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| SkyAlloysAndPower_DRHP_SEBI.pdf | 25 | 25 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| TrenzetInfra_DRHP_SEBI.pdf | 11 | 11 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| VaibhavVyapaar_DRHP_NSE_Emerge.pdf | 19 | 19 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| **All (10 documents)** | 181 | 181 | 0 | 0 | 0 | 0 | 0 | **100.0%** | **100.0%** | 1 |

Wrong values shown in the asked slot: 0; of these, carrying a doubt flag: 0.

## Misses by field and type

| Field | Misses | Types |
|---|---|---|

## Not correct (row level)

- NexaDefenceIndia_DRHP_NSE_Emerge.pdf: value shown on a blank field: fin.revenue_from_operations[2026-03-31]
