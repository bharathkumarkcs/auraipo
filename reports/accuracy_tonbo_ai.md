# Accuracy against verified answers: TRAIN

Set: TRAIN. Mode: AI-assisted (AI fallback reader, code-verified). Rows are the keyed fields only (not all 25), so the denominator is the rows shown below.

Correct = value, period and page all match. Reviewer of the answer key: AI review, not a bank person.
Recall = correct of all rows. Precision = correct of the rows where a value was shown.

| Document | Rows | Correct | Wrong value | Wrong page | Wrong period | Wrong scale/sign | Missing | Recall | Precision | Shown on blank |
|---|---|---|---|---|---|---|---|---|---|---|
| Tonbo_RHP_2026-10_BSE.pdf | 30 | 30 | 0 | 0 | 0 | 0 | 0 | 100.0% | 100.0% | 0 |
| **All (1 documents)** | 30 | 30 | 0 | 0 | 0 | 0 | 0 | **100.0%** | **100.0%** | 0 |

Wrong values shown in the asked slot: 0; of these, carrying a doubt flag: 0.

## Misses by field and type

| Field | Misses | Types |
|---|---|---|

## Not correct (row level)


## AI fallback reader (this run)

| Document | AI calls | Cache hits | Verified and added | Rejected by code | Cost (USD) |
|---|---|---|---|---|---|
| Tonbo_RHP_2026-10_BSE.pdf | 6 | 0 | 12 | 8 | 0.0140 |

Total cost of new AI calls this run: 0.0140 USD; per document: 0.0140 USD (cached answers cost nothing).
Keyed rows where an AI-assisted value was shown: 1; correct: 1.
Every AI value is labelled AI_ASSISTED_VERIFIED for the reviewer; none is auto-approved.
