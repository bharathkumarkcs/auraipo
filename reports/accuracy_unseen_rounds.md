# Unseen accuracy, round by round

Each set below was scored **once**, after the rules were frozen, on documents no rule had been tuned on.
These are the only numbers in this project that can be called unseen. Answer keys: AI review, not a bank person.
Rows are the keyed fields of each document (cover terms and up to four periods of revenue, PAT, diluted EPS,
net worth, cash from operations and contingent liabilities), not all 25 fields.
Interval = 95% Wilson score interval on recall.

| Round | Set | N documents | Correct / all keyed rows | Recall | 95% interval | Precision | Wrong shown values carrying a doubt flag |
|---|---|---|---|---|---|---|---|
| W5 | wave-5 sealed set (now DEV2) | 10 | 144 / 225 | 64.0% | 57.5 – 70.0 | 82.8% | not measured then |
| W6 | `datasets/UNSEEN_W6.yaml` (locked; rules hash checked) | 10 | 194 / 247 | **78.5%** | 73.0 – 83.2 | 91.9% | 4 of 11 |
| R | reserve (`eval/gold/verified_reserve/`, first time) | 4 | 63 / 87 | 72.4% | 62.2 – 80.7 | 92.6% | 0 of 4 |
| **Pooled** | all unseen first looks | 24 | **401 / 559** | **71.7%** | 67.9 – 75.3 | | |

**Target T1 (recall ≥ 95% on a fresh unseen set of at least 10 documents) is not met.** The best unseen
result is W6 at 78.5%.

## W6 make-up
3 bank/NBFC/ARC (Arohan Financial Services, Navi, Prasaditya ARC), 3 SME on NSE Emerge (Smartdata
Enterprises, Bhadora Industries, Pooja Logistics) and 4 mainboard (Sitaram Denims, IL JIN Electronics,
Meganet Technologies, Hindustan Coca-Cola Holdings). **No scanned document**: no recent public offer
document without a text layer was found, and a scanned file cannot be keyed by the text-only builder
without running OCR first, which would break the keys-before-reading rule. URLs and SHA-256 are in
`datasets/UNSEEN_W6.yaml` and `samples/MANIFEST.json`.

## W6 after scoring (not an unseen number)
Reading the W6 errors showed that 9 net-worth keys were wrong. Navi, Hindustan Coca-Cola Holdings and
Meganet each print an explicit "Net Worth" row (owners' net worth, accounting-ratios section, pages 476,
345 and 415) that differs from total equity, and the key had used total equity. The reader showed the
printed Net Worth. The keys were corrected in `eval/gold/specs_w6/` and rebuilt; the CSV files were not
edited by hand. Recount against the corrected keys, with no reader re-run: **203 / 247 = 82.2% recall,
precision 96.2%**. This recount comes after the errors were read, so it is not an unseen number. W6 is now
development data.

## W6 misses by cause, as scored
| Cause | Rows | Notes |
|---|---|---|
| Net worth key error (see above) | 9 | reader right, key wrong |
| Net worth not found | 10 | IL JIN (net worth printed only as total equity with non-controlling interests), Smartdata ("Shareholders' Funds" label), one stub column each in Bhadora and Meganet |
| Contingent liabilities not found | 14 | single-line summaries with no "Total" row (Smartdata, Sitaram), stub-only tables |
| Revenue / PAT wrong period | 6 | Pooja Logistics: consolidated (2 years) and standalone (3 years) tables side by side |
| Revenue / PAT missing | 8 | Arohan PAT, all four periods ("Profit after tax for the period/ year" on an NBFC statement); Bhadora revenue, all four periods ("I. Revenue from operations Note 18" row) |
| Cover terms missing | 4 | legal name (Bhadora, Navi), fresh-share count (Bhadora, Pooja) |
| Wrong page | 2 | value right, cited page outside the key's pages |

## How the next round must run
W6 is burnt. The next fresh set needs 10 new documents (including bank/NBFC, SME and, if one can be found
and keyed, a scanned file), keys written first, `status: locked` with the rules hash, and one scoring run
with `--split` for the new set.
