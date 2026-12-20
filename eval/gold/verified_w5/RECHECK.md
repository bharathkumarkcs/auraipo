# Wave-5 Answer Key Quality Re-check

Reviewer: `AI review 2, not a bank person`
Method: Random 25% sample (57 of 225 anchored rows, seed 42) re-read directly from the cited PDF pages without reading the earlier quote column first, plus targeted checks on the 16 scanned pages, the 3 banking/NBFC issuers, and period/scope headers.

## Summary

- **Rows rechecked:** 57 of 225 (25.3%)
- **Rows that agree:** 57
- **Rows that disagree:** 0 (0 values/units/periods wrong)
- **Additional conflict discovered across pages:** 1 (`ShreeBalajeeTapes_DRHP_SEBI.pdf`, `fin.net_worth`, `2026-03-31`)

## Fixes / Conflict updates logged

| Document | Key | Period | Before value | After value | Page(s) | Reason |
|---|---|---|---|---|---|---|
| `ShreeBalajeeTapes_DRHP_SEBI.pdf` | `fin.net_worth` | `2026-03-31` | `681.78` | `681.78 \| 714.78` (`conflict_retained`) | 86, 88 | Page 88 prints `681.78` (`Net Worth (7)`) while page 86 prints `714.78` (`Net worth`). Recorded both without choosing. |

## All conflict rows in `eval/gold/verified_holdout_w5/` (treat as blank/conflict in scorer)

| Document | Key | Period | Printed figures | Page(s) | Reason |
|---|---|---|---|---|---|
| `YogirajPowertech_DRHP_SEBI.pdf` | `fin.eps_diluted` | `2025-03-31` | `57.08 \| 5.19` | 20 | Both pre-bonus (`57.08`) and post-bonus (`5.19`) EPS printed on page 20. |
| `YogirajPowertech_DRHP_SEBI.pdf` | `fin.eps_diluted` | `2024-03-31` | `18.91 \| 1.72` | 20 | Both pre-bonus (`18.91`) and post-bonus (`1.72`) EPS printed on page 20. |
| `ShreeBalajeeTapes_DRHP_SEBI.pdf` | `fin.net_worth` | `2026-03-31` | `681.78 \| 714.78` | 86, 88 | Page 88 prints `681.78` while page 86 prints `714.78`. |

## Targeted checks

1. **Scanned pages (`AdityaCreativeOrnaments_DRHP_SEBI.pdf`, 16 pages: 250, 267–281):**
   - Rendered and visually inspected pages 250 and 267. Page 250 (printed 247) is a rotated scanned statement of secured loans (`ANNEXURE-II`); pages 267–281 (printed 263–277) are the scanned Independent Auditor's Assurance Report on Unaudited Proforma Condensed Combined Financial Information. None of the 25 mandatory summary P&L/BS/CFO/EPS fields are sourced solely from these scanned pages.
2. **Banking / NBFC issuers (`CapitalSmallFinanceBank_RHP_SEBI.pdf`, `VeritasFinance_RHP_SEBI.pdf`, `BajajHousingFinance_DRHP_SEBI.pdf`):**
   - Banking/NBFC statements report `Total income` / `Interest income` + `Fee and commission income` / `Total revenue from operations` rather than manufacturing revenue, and `Net worth` / `EBITDA#` with bank-specific definitions. All sampled rows (18/18 across the 3 issuers) match the printed tables and units (`INR_MILLION` / `INR`).
3. **Period & standalone vs consolidated headers:**
   - Verified `FULL_YEAR` (`*-03-31`), stub periods (`2026-09-30`, `2026-06-30`, `2023-09-30`, `2014-11-30`), and consolidated vs standalone labels (`AdityaCreativeOrnaments`, `EcoFuelSystems`, `ShreeBalajeeTapes` consolidated; `AirproTechnology` standalone). All 57 sampled rows match their column headers.
