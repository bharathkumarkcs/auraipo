# Blind run: extractors across the public sample documents (counts only; no gold; no accuracy claim)

Run via `python eval/extract/blind_run.py <pdf> reports/bench/blind/<name>.json`.
No rule was tuned to unseen documents. **Harit is a hold-out: nothing here is scored against its gold file, and only counts are recorded.** A returned fact or candidate is not evidence that a value is verified against the page image.

| Document | Pages read | Routing (DIGITAL / OCR) | Statement pages (chosen / found) | Facts (NOT_DISCLOSED) | Financial candidates (keys) | Periods found | Footing (PASS / NOT_CHECKED) | Crashes | Seconds |
|---|---|---|---|---|---|---|---|---|---|
| `Tonbo_RHP_2026-10_BSE.pdf` | 554 | 554 / 0 | 9 / 9 | 151 (10) | 356 (46) | 4 | 36 PASS / 0 NOT_CHECKED | 0 | 10.1 |
| `HDB_DRHP_2024-10_SEBI.pdf` | 713 | 712 / 1 | 6 / 6 | 44 (7) | 410 (43) | 5 | 25 PASS / 10 NOT_CHECKED | 0 | 22.3 |
| `Encube_Ethicals_DRHP_2026-08_SEBI.pdf` | 503 | 503 / 0 | 7 / 7 | 42 (13) | 267 (44) | 3 | 21 PASS / 0 NOT_CHECKED | 0 | 27.7 |
| `Harit_Industries_DRHP_2026-03_NSE_Emerge.pdf` | 546 | 542 / 4 | 8 / 7 | 23 (0) | 282 (36) | 4 | 32 PASS / 0 NOT_CHECKED | 0 | 11.5 |
| `Monomark_ADRHP_2026-09_SEBI.pdf` | 24 | 24 / 0 | 0 / 0 | 6 (0) | 0 (0) | 0 | none | 0 | 0.4 |
| `Monomark_Prospectus_2026-11_SEBI.pdf` | 8 | 8 / 0 | 0 / 0 | 0 (0) | 0 (0) | 0 | none | 0 | 0.2 |

## Notes

- **Zero crashes** across all six documents (`crashes: []` in every JSON report under `reports/bench/blind/`).
- **Zero candidates without a period** across all four full offer documents (`financial_candidates_without_period: 0`).
- **Monomark documents:** `Monomark_ADRHP_2026-09_SEBI.pdf` (24-page addendum) and `Monomark_Prospectus_2026-11_SEBI.pdf` (8-page abridged prospectus) contain no full restated financial statements, so `0` statement pages and `0` financial candidates are expected.
- **Harit:** 4 pages routed `OCR` were read from the text layer only; 7 of 8 chosen statement pages yielded detected statements (one chosen page held an auxiliary table without a primary statement marker).
- **Footing:** `assets = equity + liabilities` is `NOT_CHECKED` where total liabilities is not printed as a separate line; the `assets = equity and liabilities` check passes on all four full documents.
