# Why the Encube DRHP gave no financial statement tables

Investigation only. **No rule or code was changed.** Pages are 0-based. Probes were run with the unchanged table reader and
`extract_financials` on pages 309 to 312 of `Encube_Ethicals_DRHP_2026-08_SEBI.pdf`. Findings come from those runs; the fixes listed at the end
were not tried.

## Short answer

Two separate things, in this order:

1. **My harness never showed the pipeline the right pages** (this is why the blind run said "none found").
2. **When pointed at those pages by hand, the pipeline does find tables, but reads them badly** (41 financial candidates, none with a period, and about half
   the rows dropped), for reasons that are specific to how Encube prints its statements.

## 1. The harness filter missed the statement pages

`blind_run.py` only read pages that (a) carry a statement title in the first 700 characters and (b) hold at least 10 numbers with two decimals.
Encube's restated statements are on pages 309 (balance sheet), 310 (profit and loss), 311 (cash flow) and 312 (changes in equity). They fail both tests:
- the pages open with "CIN No : U24230MH1995PLC092485 / Rs in Millions (Unless Otherwise Stated)", and the title is in a header the text layer places elsewhere;
- Encube prints **whole millions with no decimals** ("18,487 13,448 10,859"), so the decimal-number test finds 0 to 6 matches per page.

The 8 pages the filter did pick (27, 37, 48, 141, 144, 221, 375, 377) are risk-factor and benchmarking tables, not statements.
So "statement pages found: none" for Encube was a harness result, not a measurement of the extractor. (The same weakness may have hidden pages in HDB and
Harit; not checked.)

## 2. What the unchanged pipeline does on pages 309 to 312

| Page | Content | Tables found | Recognised as | Rows kept |
|---|---|---|---|---|
| 309 | balance sheet | 1 | unknown | 21 |
| 310 | profit and loss | 1 | pnl | 13 of about 25 printed lines |
| 311 | cash flow | 1 | unknown | 60 |
| 312 | changes in equity | 1 | unknown | 24 |

Over the four pages: 41 candidates, 9 keys, **107 unmapped rows**. Unit "Rs in Millions" was detected (scale 1,000,000) and scope restated_consolidated.
Whole-number amounts parse as numbers. The problems are these four:

**A. Dates are not understood, so no value has a period.** Column headers read "31st March 2026", "31st March 2025", "31st March 2024".
`parse_period` returns no date for "31st March 2026" and also none for "31 March 2026"; it only parses "March 31, 2026". Every column has `period_end = None`
(and `kind = UNKNOWN`), so all 41 candidates carry no period.

**B. The Notes column counts as a value column, which breaks row arity.** The header cell "Notes" is merged into the title cell, so the reader sees 4 value
columns (Notes + three years) instead of 3. Rows with a note number have 4 cells and are kept, with the note number as a value (revenue becomes
`18, 18,487, 13,448, 10,859`; the 18 is the note number). Rows with no note number have 3 cells and are **dropped with `ROW_ARITY_MISMATCH`**
(27 flags on page 310). Dropped on page 310: Total income, Cost of materials consumed ("20(a)"), Purchases of stock-in-trade, Total expenses,
Restated Profit before Tax, Total Tax Expenses, Restated Total Comprehensive Income and others. Dropped rows are exactly the ones carrying the totals.
Note numbers such as "20(a)" and "17.1" also appear in label or value positions.

**C. Duplicates follow from B.** Because the note number is taken as a value, the same key gets 4 candidates per line and every one carries `DUPLICATE_LABEL`.

**D. The balance sheet and cash flow are not recognised.** `detect_statement` needs a marker label (for example "total assets", "net cash from operating
activities"). On page 309 the "Total assets" row is one of the rows dropped under B, and Encube's cash-flow label is "Net cash flows generated from
operating activities", which is not in the marker list. So both stay `unknown`, and `extract_financials` can only use them through the "continuation table"
fallback.

## What this says about the Tonbo result

The 176 of 176 Tonbo figure was on pages chosen by hand, in a layout where every row has the same number of cells and dates read "March 31, 2026".
Encube differs on all of those points. This is a measured limitation of the current reader and label rules, not a one-off.

## Not checked (UNSURE)

- Whether the same causes explain HDB (only 25 candidates, P&L on one page) and Harit; HDB is a lender and may also use different line items.
- Whether the 107 unmapped rows are labels worth mapping, or notes and sub-items.
- The values themselves: nobody compared them with the page images.

## Fixes that would address it (not done: no rule edits were allowed)

1. Parse day-first and ordinal dates ("31st March 2026", "31 March 2026") in `parse_period`.
2. Treat a "Notes" header as its own column, set aside as `note_ref`, even when merged with the title text.
3. Do not drop a row whose cell count equals the period count when the note is absent; accept both 3-cell and 4-cell rows once the Note column is known.
4. Add statement markers from this layout ("Net cash flows generated from operating activities").
5. Make the harness choose statement pages by looking for restated-statement labels, not title and decimals.
Each would need tests on both Tonbo (176 guard) and Encube.
