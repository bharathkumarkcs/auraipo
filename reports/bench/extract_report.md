# P3.2 restated-financials extractor: hit rate on the Tonbo RHP

**The gold file (`eval/gold/tonbo_rhp_gold_draft.csv`) is an unverified draft: every row has status
`DRAFT_UNVERIFIED`. These hit rates are against that draft. They are not a final accuracy number.**

Also: the label rules in `fields/label_rules_financials.yaml` were written with sight of the Tonbo
labels, so this is not a blind test. Pages 91, 92, 93, 94 (0-based). Exact `Decimal` equality.

| Measure | Result |
| --- | --- |
| Gold values on pages 91 to 94 | 176 (44 fields x 4 periods) |
| Hits | 176 / 176 |
| Misses | 0 |
| By period (, , , ) | 44/44 each |
| By field | every field 4/4 (full list in `reports/bench/extract.json`) |
| Page 333 vs page 93 (same key and period) | 68 compared, 68 equal |

Page 333 is not in the gold file; it is used only as a cross-check of the summary P&L.
One reader bug was found and fixed on the way: a row of three dashes and one number
(`Long Term Borrowings - - - 152.72`) opening a table was dropped (0/4 before the fix).
Rows with no rule (for example "Other Financial Assets", cash-flow add-backs) are listed as
`unmapped_labels` in the JSON, not guessed. Gold keys `bs.*` and `cf.*` are not in Annex A.

## Extension: issuer and offer text facts (`reports/bench/extract_facts.json`)

Same caveat: the gold is an unverified draft and the rules were written with sight of the Tonbo text.
Pass 2 added 14 rules (offer size and structure, price band, offer expenses, dates, anchor lock-in, objects, P/E at cap).
The draft gold has 105 non-financial rows.

| Measure | Pass 1 | Pass 2 |
| --- | --- | --- |
| Hits (exact after normalisation; `[●]` must give NOT_DISCLOSED) | 14 / 105 | 28 / 105 |
| NO_RULE (no rule built) | 91 | 75 |
| VALUE_DIFFERS | 0 | 2 (paraphrased gold text, see below) |

**Not disclosed, by rule (value None, status NOT_DISCLOSED, never a guess):** price floor and cap (printed "Price Band of ₹ [●] to ₹ [●]",
page 143), Offer-for-Sale value (page 88), offer expenses (page 138), P/E at cap price (page 143). A printed number is read when present
(unit tests with synthetic numbers); the Tonbo RHP prints none of these four.

**VALUE_DIFFERS (2):** `objects.purpose` and `objects.proceeds_to_company`. The gold holds a paraphrase ("Listing benefits and liquidity ...",
"NIL (Offer for Sale only)"). The rules return the printed sentence and "NIL" from "Our Company will not receive any proceeds from the Offer".
An exact-string score cannot match a paraphrase; a human should decide which form the dictionary wants (UNSURE).

**Still NO_RULE (75):** issuer text and lists (legal name, addresses, RoC, promoters, BRLM, registrar, auditor, exchanges, compliance officer: 14),
issue type, board, fresh issue (the page says only that the Offer is an Offer for Sale; no sentence to quote): 3, per-holder tables
(selling-shareholder shares, weighted average cost, pre-offer holdings: 47), non-promoter lock-in, secondary price, EPS/RoNW/NAV/peer P/E
and legal materiality thresholds (11).

**Key naming:** gold keys (`issue.price_floor`, `issue.bid_open_date`) differ from the Annex A dictionary keys (`issue.price_band_floor`,
`issue.open_date`). The extractor follows the gold keys. A key map is needed before the two are joined (open item for the integrator).

**Evidence page:** each fact keeps the first page that matches. For `issue.anchor_max_share_of_qib` that is page 2 (gold: 88) and for
`objects.proceeds_to_company` page 59 (gold: 138), because the same sentence is printed earlier. Values are the same. See
`reports/bench/gold_page_disputes.md`: the gold pages for dates and face value are correct.

## Pass 3: issuer, lead managers, offices, shareholding, selling-shareholder tables

Same caveat: draft gold (unverified), rules written with sight of the Tonbo text. Rules follow the document's own headings and column
labels, not Tonbo values. Result by `python eval/extract/score_facts.py` (strict: exact value; table subjects compared ignoring case,
spacing and footnote marks only):

| Measure | Pass 2 | Pass 3 |
| --- | --- | --- |
| Hits | 28 / 105 | 68 / 105 |
| NO_RULE | 75 | 18 |
| SUBJECT_NOT_FOUND (table row exists, holder named differently in gold) | n/a | 15 |
| VALUE_DIFFERS | 2 | 4 |

**New rules (text):** legal name, issue type, promoters, designated exchange, listing exchanges, lead managers, registrar, registered and
corporate office, RoC, compliance officer, statutory auditor, weighted-average EPS (basic, diluted) and RoNW, three litigation
materiality thresholds. **New rules (tables):** pre-Offer shareholding (shares and %), selling-shareholder shares and weighted average cost.
Share capital (authorised, paid-up, securities premium) was already covered in pass 1 and 2; no further share-capital gold rows exist.

**The 4 VALUE_DIFFERS:** `issuer.legal_name` and `issuer.promoters` are printed in capitals on the cover ("TONBO IMAGING INDIA LIMITED"); the
gold has title case. Equal if case is ignored (2 rows). The extractor returns the printed text and does not change case.
`objects.purpose` and `objects.proceeds_to_company` stay as printed text (decision pending); the gold holds a paraphrase.

**The 15 SUBJECT_NOT_FOUND** are labelling conventions in the gold, not wrong numbers: "Promoters total (A)" vs printed "Total (A)",
"Vinimaya Advisory LLP (Promoter Group)" vs "Vinimaya Advisory LLP", "CEAQ Singapore/India" aliases, and 5 selling shareholders that appear only
on the list on page 462 (the cover table holds 10 of 13). For 13 of the 15 the gold value was extracted under another subject. These are
counted as misses; no alias map was added to the extractor.

**Still NO_RULE (18):** `issuer.board` (gold says it is derived from Reg 6(1), not printed), `issue.fresh_issue` (no sentence to quote),
non-promoter lock-in, secondary price, RoNW and NAV per period (4 + 2 rows), peer P/E (6 rows), trade payables and creditor threshold.
Those need period-aware table rules not built here.

**Blind test:** none run. No second RHP was available in the local data folder at the time. See notes.

## Pass 4: structural rules for shareholding, lock-in, peer P/E, board

Rules use printed structure only (`backend/app/extract/facts_structural.py`, `facts_tables.py`); no holder name or gold value.
- **Shareholding pattern (SEBI summary table):** category rows "(A) ...", "(B) ...", "(C1)/(C2) ..." and "Total" read by the standard
  roman-numeral column order (III) holders, (IV), (V), (VI), (VII) total, (VIII) %. A row is kept only if (VII) = (IV) + (V) + (VI);
  numbers split over two lines are rejoined only when the join is the only valid number. Gives `holding.pre_offer_shares/pct[<category> (X)]`,
  `cap.promoter_pre_pct` (row A) and `cap.pre_issue_shares` (Total row).
- **Promoter / selling-shareholder table:** starts at any section heading ending "(A)" that names promoters; a "Total (X)" or "Sub-total (X)"
  row is named by its section heading ("Promoters total (A)"); a row printed with [●] is NOT_DISCLOSED.
- **Non-promoter lock-in:** the Regulation 17 sentence ("entire pre-Offer ..." / "held by persons other than our Promoters ... locked in for a
  period of six months from the date of Allotment"), not the promoter-excess sentence. Value "6 months from Allotment".
- **Peer P/E:** Highest / Lowest / Average rows inside the P/E block only (stops at a P/B, EV or RoNW heading), continued onto the next page.
  [●] gives NOT_DISCLOSED.
- **Board:** "listed on the SME Platform" (or SME Exchange, NSE Emerge, BSE SME) on the first three pages gives SME; "listed on the Stock
  Exchanges ... BSE / National Stock Exchange" gives MAINBOARD. Derived from the printed listing venue (UNSURE: the enum spelling the
  dictionary wants).

**Tonbo against the DRAFT gold (unverified, rules not blind):** 77 / 105 (pass 3: 68). New hits: Promoters total (A) x2, Selling
Shareholders total (D) x2, issuer.board, non-promoter lock-in, peer P/E highest / lowest / average. Financial guard 176 / 176 unchanged.
Remaining: NO_RULE 13 (issue.fresh_issue paraphrase, secondary price, RoNW x4 and NAV x2 per period, named peer P/E x3, trade payables and
creditor threshold), SUBJECT_NOT_FOUND 11 (gold aliases such as "CEAQ India", "Total A+B+C+D" without brackets, holders suffixed
"(Promoter Group)", and 5 selling shareholders listed only on page 462), VALUE_DIFFERS 4 (unchanged, see pass 3).

**DRHPs, counts only (no gold; every value UNSURE):**

| Document | Pattern categories read | cap.promoter_pre_pct | cap.pre_issue_shares | Lock-in | Peer P/E rows | Board |
|---|---|---|---|---|---|---|
| HDB | A, B, C2 (p123) | read | read | read (p126) | 3 (p144) | MAINBOARD |
| Harit | A, B (p115); Total row skipped (split number fails the (VII) check) | read | not read | not found | 3 (p141) | SME |
| Encube | A, B (p118) | read | read | read (p114) | 3 (p132) | MAINBOARD |

Consistency only (not accuracy): in every document the category percentages read add up to 100.00.
Not built: selling-shareholder tables in the three DRHPs (`offer.*` 0 each; their layouts differ from the Tonbo cover table and were not
diagnosed), the promoter/selling-shareholder holding table in the DRHPs (`holding.*` from that table: 0; their section headings were not
diagnosed), RoNW / NAV per period, named peer P/E.
