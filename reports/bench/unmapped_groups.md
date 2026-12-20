# Unmapped financial rows by structure (T4): counts

Counts from `eval/extract/unmapped_groups.py` on statement pages chosen by `statement_pages`. **No gold is used and no
accuracy is claimed.** Label text is written only for the dev set (HDB); for the hold-out (Harit) only structure-class
counts were produced and no label was read into a rule. Encube was not run in this session (not opened, by instruction).
Encube's earlier count (195, `blind_report.md`) is unchanged.

| Document | Unmapped rows before | After this session | Notes |
| --- | --- | --- | --- |
| HDB (dev) | 155 | 153 | two P&L rows mapped: "Deferred tax (credit)" variants |
| Harit (hold-out, counts only) | 129 | 129 | no rule was written from Harit labels |
| Encube | 195 | not re-run | not opened |

## Structure classes (HDB, after)

| Statement / class | Rows | What it is | Handling |
| --- | --- | --- | --- |
| cf / OTHER_LINE | 41 | lender cash-flow lines (interest paid, purchase of investments, debt issued and repaid ...) | no Annex A field: stay NO_MAPPING |
| cf / ADJUSTMENT_OR_MOVEMENT | 14 | "Increase/decrease in ...", "Add/Less ..." working-capital lines | no Annex A field: stay NO_MAPPING |
| cf / ASSET_LINE, LIABILITY_LINE | 14, 8 | investments, loans, receivables, payables movements | no Annex A field |
| bs / ASSET_LINE, LIABILITY_LINE, OTHER_LINE | 15, 12, 9 | lender balance-sheet lines (loans, debt securities, subordinated liabilities ...) | no Annex A field |
| bs / LABELLESS_ROW | 5 | subtotal rows with no label in the text layer | cannot be named without guessing from position |
| pnl / OTHER_LINE | 18 | lender income and expense lines | no Annex A field, or meaning differs (see below) |
| pnl / TOTAL_OR_SUBTOTAL | 4 | "Sub total (A)", "Sub total (B)" of other comprehensive income | no Annex A field |
| */ MERGED_LINES | 5 | two printed lines read as one label (column overlap in the reader) | reader issue, not a label issue |

## What was added, and what was refused

- Added (same line, different wording): `fin.deferred_tax` for "Deferred tax charge / (credit)" (P&L only; the balance-sheet
  "Deferred tax assets (Net)" stays NO_MAPPING). Tests: `test_label_rules_variants.py`.
- Refused on purpose, tests keep them NO_MAPPING: "Purchase of fixed assets" (ambiguous), "Depreciation, amortization and
  impairment" (impairment changes the meaning), cash at the **beginning** of the year, and closing cash in the cash-flow
  statement (an earlier session decided it stays unmapped).
- New structural fact rules: RoNW, RoE and NAV per period (`app/extract/facts_ratios.py`), two layouts. Checked on text:
  Tonbo RoNW and NAV values equal the draft gold rows (RoNW -3.25 / 9.75 / 20.20 / 52.72; NAV 94.01 / 96.57; against an
  unverified draft); HDB RoE and NAV read for five periods from the "Particulars" header dates.
- **Not done:** named peer P/E. The peer comparison table is printed one token per line (headers and names wrapped), so a
  text rule would guess columns; it needs the positional table reader. Selling-shareholder tables and promoter holding
  already have rules in `facts_tables.py` and `facts_structural.py`; no change was needed there.
