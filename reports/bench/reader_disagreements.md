# Reader A (own table reader) vs Reader B (Docling 2.158.0): disagreements

Pages 93 (summary P&L) and 333 (full restated P&L) of the Tonbo RHP, 0-based. Source: `reports/bench/reader.json`, key `reader_b`
(`python eval/reading/reader_b.py`). Comparison is by row label, then cell by cell with Decimal equality and no tolerance (Annex D.9).
Cells in agreement: 96 of 96 (page 93) and 76 of 76 (page 333). **Numeric disagreements: 0.** All differences are in row labels and row splitting.

## A. Rows with a label B did not reproduce (page 333): the three wrapped labels

| # | Reader A label (one row) | Reader B label | Numbers (A raw) | Numbers agree | What B did differently |
| --- | --- | --- | --- | --- | --- |
| 1 | Restated Profit / (Loss) for the period / year, net of tax | "Restated Profit / (Loss) for the period / year, net of" | (177.37), 508.80, 727.57, 685.43 | yes | B cut the label: the word "tax" went into the first value cell |
| 2 | Remeasurement of the Gain /(Loss) of defined benefit plans | "(i) Items that will not be reclassified to profit or loss Remeasurement of the Gain /(Loss) of defined benefit plans" | 0.63, (2.59), (0.38), 1.37 | yes | B merged the section heading (i) into this row's label |
| 3 | Tax relating to remeasurement of defined benefit plans | "reclassified to profit or loss Tax relating to remeasurement of defined benefit plans" | (0.16), 0.65, 0.10, (0.36) | yes | B merged the tail of the heading (ii) into the label; the first half "(ii) Income tax relating to items that will not be" is a separate B row with no numbers |

B's value rows carry one extra leading cell (the Note column, empty in rows 2 and 3); the comparison sets it aside.

## B. Rows only in Reader B (headings with no numbers)

| Page | B-only row | Why A has no row |
| --- | --- | --- |
| 93 | Expenses | section heading, no values |
| 93 | Tax expense | section heading |
| 93 | Other Comprehensive Income | section heading |
| 93 | (i) Items that will not be reclassified to profit or loss | heading |
| 93 | (ii) Income tax relating to items that will not be reclassified to profit or loss | heading |
| 93 | (iii) Items that will be reclassified to profit or loss | heading |
| 333 | Expenses | section heading |
| 333 | Tax expense | section heading |
| 333 | Other Comprehensive Income | section heading |
| 333 | (ii) Income tax relating to items that will not be | first half of a wrapped heading (see A.3) |
| 333 | (iii) Items that will be reclassified to profit or loss | heading |

(The B-only labels on page 333 that belong to A.1 to A.3 are listed there and not repeated.)

## C. Rows only in Reader A

None, other than the three in A, which B did read (by numbers) under a different label.

## Reading

- On these two pages the two readers give the same numbers in every cell. The disagreement is label quality: A keeps wrapped labels whole;
  B splits or merges them with neighbouring headings.
- Two pages is not enough to say anything about other tables. Reader B is not wired into the pipeline (UNSURE for scanned or merged-cell tables).
- B took 58 s for the two pages with models cached (121 s with the first download).
