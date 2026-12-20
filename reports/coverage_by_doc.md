# Bank mandatory fields found per document (coverage, not accuracy)

| Bank field | Sev. | Tonbo_RHP_2026-10_BSE.pdf | Tonbo_DRHP_2025-12_NSE.pdf | HDB_DRHP_2024-10_SEBI.pdf | Encube_Ethicals_DRHP_2026-08_SEBI.pdf |
|---|---|---|---|---|---|
| issuer name | CRITICAL | Y | Y | Y | Y |
| industry | CRITICAL | Y | Y | Y | Y |
| issue type | CRITICAL | Y | Y | Y | Y |
| fresh issue amount | CRITICAL | Y | Y | Y | Y |
| offer for sale amount | CRITICAL | [●] | [●] | Y | Y |
| offer for sale shares | CRITICAL | Y | Y | [●] | [●] |
| total issue size | CRITICAL | [●] | [●] | Y | Y |
| price band | CRITICAL | [●] | n/a | n/a | n/a |
| lot size | CRITICAL | [●] | n/a | n/a | n/a |
| open and close dates | CRITICAL | Y | n/a | n/a | n/a |
| listing exchange | CRITICAL | Y | Y | Y | Y |
| lead managers | CRITICAL | Y | Y | Y | Y |
| registrar | NON | Y | Y | Y | Y |
| objects of issue | CRITICAL | Y | Y | Y | Y |
| pre and post issue shares | CRITICAL | Y | Y | [●] | Y |
| revenue | CRITICAL | Y | Y | Y | Y |
| EBITDA | NON | Y | - | - | - |
| PAT | CRITICAL | Y | Y | Y | Y |
| net worth | CRITICAL | Y | Y | Y | Y |
| total debt | NON | Y | Y | Y | - |
| operating cash flow | CRITICAL | Y | Y | Y | Y |
| diluted EPS | CRITICAL | Y | Y | Y | Y |
| contingent liabilities | NON | Y | Y | Y | Y |
| implied market capitalisation inputs | CRITICAL | [●] | n/a | n/a | n/a |
| anchor investor fields | CRITICAL | n/a | n/a | n/a | n/a |

| Document | Split | Found | Not in this document type | Printed blank |
|---|---|---|---|---|
| Tonbo_RHP_2026-10_BSE.pdf | train | 19/25 | 1 | 5 |
| Tonbo_DRHP_2025-12_NSE.pdf | train | 17/25 | 5 | 2 |
| HDB_DRHP_2024-10_SEBI.pdf | train | 17/25 | 5 | 2 |
| Encube_Ethicals_DRHP_2026-08_SEBI.pdf | train | 17/25 | 5 | 1 |
| Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf | holdout | 6/25 | 4 | 1 |

Y = found; n/a = this document type never holds the field; [●] = printed blank;
- = missed. Hold-out documents show the totals only (ACCURACY_PLAN section 7).
