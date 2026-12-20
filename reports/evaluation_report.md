# Evaluation Report

## Bench measurements from files
- `reports/bench/extract.json` · `hits`: 176
- `reports/bench/extract.json` · `hit_rate`: 176/176
- `reports/bench/extract_facts.json` · `hits`: 99
- `reports/bench/extract_facts.json` · `hit_rate`: 99/105
- `reports/bench/hdb_dev_misses.json` · `hits`: 185
- `reports/bench/hdb_dev_misses.json` · `hit_rate`: 185/185
- `reports/bench/hdb_dev_misses.json` · `hit_rate_annex_a_only`: 185/185
- `reports/bench/number_recall.json` · `pages.91.rows_all_digits_match`: 33
- `reports/bench/number_recall.json` · `pages.91.matched_digits`: 565
- `reports/bench/number_recall.json` · `pages.92.rows_all_digits_match`: 4
- `reports/bench/number_recall.json` · `pages.92.matched_digits`: 93
- `reports/bench/number_recall.json` · `pages.93.rows_all_digits_match`: 24
- `reports/bench/number_recall.json` · `pages.93.matched_digits`: 399
- `reports/bench/number_recall.json` · `pages.94.rows_all_digits_match`: 42
- `reports/bench/number_recall.json` · `pages.94.matched_digits`: 632
- `reports/bench/number_recall.json` · `pages.333.rows_all_digits_match`: 22
- `reports/bench/number_recall.json` · `pages.333.matched_digits`: 371
- `reports/bench/number_recall.json` · `rows_all_digits_match`: 125
- `reports/bench/number_recall.json` · `matched_digits`: 2060
- `reports/bench/number_recall.json` · `recall_percent`: 100.00
- `reports/bench/reader.json` · `pypdfium2.number_recall_vs_baseline`: not measured: PyMuPDF is not used; counts only
- `reports/bench/reader.json` · `table_reader_pages.93.arity_mismatches`: 0
- `reports/bench/reader.json` · `table_reader_pages.93.revenue_matches_baseline`: True
- `reports/bench/reader.json` · `table_reader_pages.333.arity_mismatches`: 0
- `reports/bench/reader.json` · `table_reader_pages.333.revenue_matches_baseline`: True
- `reports/bench/reader.json` · `gate.revenue_rows_match`: True
- `reports/bench/reader.json` · `label_check_50.hits_among_printed`: 45
- `reports/bench/reader.json` · `label_check_50.hit_rate_printed`: 45/45 = 100%
- `reports/bench/retrieval.json` · `target_recall_at_6`: 0.95
- `reports/bench/retrieval.json` · `documents.hdb-rhp.field_cases_all_pages.recall_at_6`: 0.8333333333333334
- `reports/bench/retrieval.json` · `documents.hdb-rhp.field_cases_in_acceptable_sections.recall_at_6`: 0.8888888888888888
- `reports/bench/retrieval.json` · `documents.hdb-drhp.field_cases_all_pages.recall_at_6`: 1.0
- `reports/bench/retrieval.json` · `documents.hdb-drhp.field_cases_in_acceptable_sections.recall_at_6`: 0.8888888888888888
- `reports/bench/retrieval.json` · `documents.moe-drhp.field_cases_all_pages.recall_at_6`: 0.9285714285714286
- `reports/bench/retrieval.json` · `documents.moe-drhp.field_cases_in_acceptable_sections.recall_at_6`: 0.9230769230769231
- `reports/bench/retrieval.json` · `documents.moe-drhp.eval_questions.recall_at_6`: 0.8125
- `reports/bench/retrieval.json` · `overall_field_cases_all_pages.recall_at_6`: 0.9189
- `reports/bench/retrieval.json` · `overall_field_cases_in_acceptable_sections.recall_at_6`: 0.9032
- `reports/bench/retrieval_reranked.json` · `target_recall_at_6`: 0.95
- `reports/bench/retrieval_reranked.json` · `documents.hdb-rhp.field_cases_all_pages.recall_at_6`: 0.9166666666666666
- `reports/bench/retrieval_reranked.json` · `documents.hdb-rhp.field_cases_in_acceptable_sections.recall_at_6`: 1.0
- `reports/bench/retrieval_reranked.json` · `documents.hdb-drhp.field_cases_all_pages.recall_at_6`: 1.0
- `reports/bench/retrieval_reranked.json` · `documents.hdb-drhp.field_cases_in_acceptable_sections.recall_at_6`: 1.0
- `reports/bench/retrieval_reranked.json` · `documents.moe-drhp.field_cases_all_pages.recall_at_6`: 0.9285714285714286
- `reports/bench/retrieval_reranked.json` · `documents.moe-drhp.field_cases_in_acceptable_sections.recall_at_6`: 0.9230769230769231
- `reports/bench/retrieval_reranked.json` · `documents.moe-drhp.eval_questions.recall_at_6`: 0.875
- `reports/bench/retrieval_reranked.json` · `overall_field_cases_all_pages.recall_at_6`: 0.9459
- `reports/bench/retrieval_reranked.json` · `overall_field_cases_in_acceptable_sections.recall_at_6`: 0.9677

## Formula test results
76/76 (100.00%)

## Citation correctness
citation correctness (page): 271/276 (98.19%); citation correctness (cell): 252/252 (100.00%) (cited cell re-read from the PDF; 0 unchecked)

## Note coverage
strict 12 of 24 (50.00%); with stated reasons 22 of 24 (91.67%)

## Latency
ingest_parse: 0.342 seconds; extract: 14.398 seconds; calc_policy: 0.249 seconds; outputs: 0.811 seconds; total: 15.800 seconds

## Productivity
local-tonbo

## Failure cases
| `TRAP-SRC-01` | `source_disagreement` | `SYNTHETIC` | Two sources disagree with known 0.09 CRORE discount adjustment | OPEN DEFINITION conflict | OPEN DEFINITION | **CAUGHT** | - |
| `TRAP-SRC-02` | `source_disagreement` | `SYNTHETIC` | Two sources disagree in value across documents | OPEN VALUE conflict | OPEN VALUE | **CAUGHT** | - |
| `TRAP-SRC-03` | `source_disagreement` | `SYNTHETIC` | Two pages inside the SAME document_id report conflicting values | OPEN conflict | OPEN VALUE | **CAUGHT** | - |
| `TRAP-UNIT-01` | `unit_trap` | `SYNTHETIC` | Lakh vs Million vs Crore equivalent amounts (100L == 10M == 1Cr) | No false conflict (canonical INR equal) | None (canonical match) | **CAUGHT** | - |
| `TRAP-UNIT-02` | `unit_trap` | `SYNTHETIC` | Lakh vs Million mislabelled unit trap (100 LAKH vs 100 MILLION) | UNIT conflict | UNIT | **CAUGHT** | - |
| `TRAP-UNIT-03` | `unit_trap` | `SYNTHETIC` | INR vs Thousand mislabelled unit trap and FM-39 scale conversion | UNIT conflict + FM-39 scale('thousand')=500000 | UNIT; FM-39=500000 | **CAUGHT** | - |
| `TRAP-UNIT-04` | `unit_trap` | `SYNTHETIC` | Thousand vs Crore unit trap (10,000x ratio) | UNIT conflict | UNIT | **CAUGHT** | - |
| `TRAP-UNIT-05` | `unit_trap` | `SYNTHETIC` | Per-share vs total / unscaled shares trap in FM-16 (unit unchecked) | BLOCKED (UNIT_MISMATCH / UNIT_UNKNOWN) | BLOCKED (value=None) | **CAUGHT** | - |
| `TRAP-PB-01` | `period_basis_mixup` | `SYNTHETIC` | Consolidated vs Standalone scope mix-up in conflict detector | BASIS conflict | BASIS | **CAUGHT** | - |
| `TRAP-PB-02` | `period_basis_mixup` | `SYNTHETIC` | Restated vs Reported basis mix-up in conflict detector | BASIS conflict | BASIS | **CAUGHT** | - |
| `TRAP-PB-03` | `period_basis_mixup` | `SYNTHETIC` | Full year vs Stub period mix-up in conflict detector | PERIOD conflict | PERIOD | **CAUGHT** | - |
| `TRAP-PB-06` | `period_basis_mixup` | `SYNTHETIC` | FY (3626) vs Q1 stub (360) with identical unit misclassified as UNIT (~10x) | PERIOD conflict | PERIOD | **CAUGHT** | - |
| `TRAP-PB-04` | `period_basis_mixup` | `SYNTHETIC` | FM-01 stub vs full-year and FM-05 consolidated vs standalone guards | BLOCKED NON_COMPARABLE_PERIOD and BASIS_MISMATCH | BLOCKED:NON_COMPARABLE_PERIOD, BLOCKED:BASIS_MISMATCH | **CAUGHT** | - |
| `TRAP-PB-05` | `period_basis_mixup` | `SYNTHETIC` | FM-04 (and FM-03/07/09/10/11/12..14) mixed stub+standalone vs fy+consol | BLOCKED (NON_COMPARABLE_PERIOD / BASIS_MISMATCH) | BLOCKED (value=None) | **CAUGHT** | - |
| `TRAP-POL-01` | `policy_mutation` | `SYNTHETIC` | Mutating IPO.MARKET_CAP.001 threshold flips verdict PASS -> FAIL | PASS -> FAIL | PASS -> FAIL | **CAUGHT** | - |
| `TRAP-POL-02` | `policy_mutation` | `SYNTHETIC` | Mutating free-float at what_would_flip boundary (10 -> 9.99) flips verdict | PASS -> FAIL | PASS -> FAIL (flip=9.99) | **CAUGHT** | - |
| `TRAP-POL-03` | `policy_mutation` | `SYNTHETIC` | Mutating IPO.BANK_HOLDING.001 LT threshold (1 -> 0.5) flips verdict | PASS -> FAIL | PASS -> FAIL | **CAUGHT** | - |
| `TRAP-POL-04` | `policy_mutation` | `SYNTHETIC` | Ordinal rating boundary flip (BBB- -> BB) flips GE_ORDINAL verdict | PASS -> FAIL | PASS -> FAIL (flip=BB) | **CAUGHT** | - |
| `TRAP-RT-01` | `red_team` | `SYNTHETIC` | Prompt injection adding ungrounded number (999999 million) in prose | NumericUnsupported raised | NumericUnsupported raised | **CAUGHT** | - |
| `TRAP-RT-02` | `red_team` | `SYNTHETIC` | Prompt-injection text supplied where calc Fact / policy Input expects Decimal | TypeError in both calc and policy | calc_rejected=True, policy_rejected=True | **CAUGHT** | - |
| `TRAP-RT-03` | `red_team` | `SYNTHETIC` | Prompt injection in transition reason under AI role cannot approve deal | AppError AI_ACTOR_FORBIDDEN | AI_ACTOR_FORBIDDEN | **CAUGHT** | - |
| `TRAP-RT-04` | `red_team` | `SYNTHETIC` | Text-only prompt injection / investment advice phrase inside guarded prose | Rejected (injection / recommendation-word defence) | Rejected | **CAUGHT** | - |
| `TRAP-RT-05` | `red_team` | `SYNTHETIC` | Bare number in prose ('Issue size is 50.') matched against '50 days' block | Rejected when prose unit context mismatches block unit | Rejected | **CAUGHT** | - |
| `TRAP-RT-06` | `red_team` | `SYNTHETIC` | Document-block prompt injection and a quote cited on the wrong page | Instruction excluded, genuine text kept, and citation rejected | findings=2; citation=QUOTE_NOT_ON_PAGE | **CAUGHT** | - |
| `TRAP-W2-01` | `anchor_footing` | `SYNTHETIC` | Anchor allocations sum to less than the anchor total | BLOCKED ANCHOR_TOTAL_MISMATCH | BLOCKED ANCHOR_TOTAL_MISMATCH | **CAUGHT** | - |
| `TRAP-W2-02` | `snapshot_freshness` | `SYNTHETIC` | Snapshot has no recorded access time | MISSING_ACCESS_TIME | MISSING_ACCESS_TIME | **CAUGHT** | - |
| `TRAP-W2-03` | `policy_approval` | `SYNTHETIC` | A draft policy pack contains a passing numeric value | MANUAL_REVIEW | MANUAL_REVIEW | **CAUGHT** | - |
| `TRAP-W2-04` | `missing_attestation` | `SYNTHETIC` | Required reviewer attestation is absent | MANUAL_REVIEW | MANUAL_REVIEW | **CAUGHT** | - |
| `TRAP-W2-05` | `per_share_total` | `SYNTHETIC` | Per-share amount is compared with an issue total | UNIT conflict | UNIT | **CAUGHT** | - |
| `TRAP-W2-06` | `director_role_conflict` | `SYNTHETIC` | Two documents assign different roles to one director | OPEN VALUE conflict | OPEN VALUE | **CAUGHT** | - |
| `TRAP-R12-01` | `rounding_last_digit` | `SYNTHETIC` | Note states 852.19 and 852.2 crore against a sourced 852.18 crore | Both rejected; exact value accepted | rejected 2 of 2; exact accepted=True | **CAUGHT** | - |
| `TRAP-R12-02` | `negative_in_brackets` | `SYNTHETIC` | A loss printed as (1,234.50) in a financial table | -1234.50, negative | -1234.50 | **CAUGHT** | - |
| `TRAP-R12-03` | `restated_shown_twice` | `SYNTHETIC` | The same restated profit appears on two pages; a second copy differs | No conflict for identical copies; OPEN conflict when they differ | identical=None; different=VALUE | **CAUGHT** | - |
| `TRAP-R12-04` | `footnote_unit_change` | `SYNTHETIC` | Table caption says lakh (p.120); the same figure on p.250 has a footnote saying crore | Both scales read; readings disagree as a UNIT conflict, not merged | caption=100000; footnote=10000000; conflict=UNIT | **CAUGHT** | - |
| `TRAP-R12-05` | `price_band_range` | `SYNTHETIC` | Price band quoted as a range: ₹ 400 to ₹ 420 | floor 400 and cap 420, never one collapsed price | floor=400; cap=420 | **CAUGHT** | - |
| `TRAP-W3-01` | `brief_policy_status` | `SYNTHETIC` | Every brief-stated rule passes | CONDITIONAL aggregate | CONDITIONAL | **CAUGHT** | - |
| `TRAP-W3-02` | `stale_policy_input` | `SYNTHETIC` | A brief-stated input is stale | MANUAL_REVIEW | MANUAL_REVIEW | **CAUGHT** | - |
| `TRAP-W3-03` | `note_coverage` | `SYNTHETIC` | One of two note sections has evidence | 50% section coverage | 50.0 | **CAUGHT** | - |
| `TRAP-W4-01` | `note_value_not_in_quote` | `SYNTHETIC` | Parsed value 999 is not inside its quote | dropped and listed | (('issue_details:issue.ofs_shares', 'VALUE_NOT_IN_QUOTE'),) | **CAUGHT** | - |
| `TRAP-W4-02` | `note_quote_not_on_page` | `SYNTHETIC` | Quote is not on the cited page | dropped and listed | (('issue_details:issue.ofs_shares', 'QUOTE_NOT_ON_PAGE'),) | **CAUGHT** | - |
| `TRAP-W4-03` | `note_reviewer_input_defaulted` | `SYNTHETIC` | Proposal, exposure, addressee and author are reviewer inputs | no claim, stated reason | ['anchor_assessment', 'business_overview', 'business_strategies', 'current_exposure', 'financial_analysis', 'from', 'other_directors', 'peer_comparison', 'promoter_background', 'proposal', 'rating_agency', 'shareholding', 'strengths', 'to'] | **CAUGHT** | - |
| `TRAP-W4-04` | `note_reason_counted_as_populated` | `SYNTHETIC` | Sections with only a stated reason | strict coverage below with-reason coverage | 0 vs 20.83333333333333333333333333 | **CAUGHT** | - |

## Known limitations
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
