# Evaluation against the bank's brief

What was measured, how, and what was not. Counts and ratios only: no figure from the bank's own files appears here. The generated numbers for the wider build are in `reports/evaluation_report.md` and `reports/scorecard.md`.

## 1. Extraction
- **Coverage, not accuracy.** Share of the bank's 25 mandatory fields with a value found (`eval/extract/coverage_by_doc.py`): Tonbo RHP 16 of 25, Tonbo DRHP 15, HDB DRHP 11, Encube DRHP 10. A further 1 to 5 fields per document do not exist in that document type, and 1 to 3 are printed blank. The hold-out document is reported as a total only (5 of 25) and was never used to write a rule.
- **Accuracy: not measured.** No person has verified real gold labels yet, so no precision figure is claimed. Pre-filled labels are marked provisional and never score.
- **Companion documents** (exchange page, post-anchor parameters, anchor letter, rating note, price-band advertisement): all read through layout readers; the anchor table is accepted only when its rows add up to the printed total; scanned pages go through OCR and are flagged for review. The Hindi advertisement is out of scope until a Devanagari model is approved.
- **Checks:** offer-term checks (amounts add up, share counts add up, price band agrees on every page) and cross-document agreement; each has a planted-error test.

## 2. Numerical accuracy
- 76 formulas on `Decimal`, 76 of 76 tests pass (`reports/evaluation_report.md`).
- Excel formulas are re-computed in code and compared; a mismatch blocks the output.
- Cross-check against the bank's sample note (local file `bank_package/derived/tonbo_crosscheck.md`): market capitalisation, the internal and aggregate limits, the headroom before the proposal, and the stop loss agree. Two differences are raised, not hidden: the sample note's single-entity limit uses net worth where the policy says paid-up capital and reserves, and the profitability years and the existing exposure differ between the bank's own documents. Both go to manual review as policy conflicts.

## 3. Traceability
Citation correctness by page: 261 of 263 checked facts (99.24%); by cell: not measured. Every note row cites a file and page, or the policy clause and the run it came from.

## 4. Policy checks
Sixteen main board rules from the bank's extract (seven brief checks, four limits, five other conditions), each with the bank's words, clause and page. On the Tonbo deal: market capitalisation and rating pass; the stop loss gives its amount and trigger price; free float is conditional on a proxy input; four checks are policy conflicts (two readings each, both shown); five need a person's attestation; the single-entity limit and the allotment-by-industry check wait for bank figures. The deal status is always manual review, by design.

## 5. Note completeness
22 of 24 note sections are filled from cited evidence on the Tonbo deal (91.7%), above the 90% target. Risks, strengths and other directors are read from the stored offer document by layout rules; each line carries its page and a quote checked on that page. The business overview and the strategies are still blank "Reviewer to write" rows (an AI draft, phase F5, would fill them). The recommendation and sign-off fields are blank by design. These are headings and tables copied with their pages, not written analysis.

## 6. Latency (real offer document, 554 pages)
Measured with `tools/bench_latency.py` on this machine: read 0.34 s, extraction 14.4 s, calculation and policy 0.25 s, outputs 0.81 s, total 15.8 s (`reports/latency.json`). OCR of a scanned advertisement adds minutes per page on CPU; it runs in the background.

## 7. Failure cases (fixed during this build, each with a regression test)
A heading word in a field name read as advice wording and stopped the note build; run-together OCR text was offered as a lead manager; the same number printed two ways (700 and 700.00) was treated as two readings; a table cell taller than a page stopped the PDF build.

## 8. Known limitations
Narrative sections and the directors list need a person (or the AI reader); the Excel allocation by category and application scenarios wait for the share-class percentages; statement footing checks are not yet run in the reading job; the section tagger is rule-based and finds 22 to 26 of 29 chapters on the train documents; no verified gold, so no accuracy number; the bank's policy words are read by OCR and need a person at the bank to confirm them; the AI reader is not switched on (it depends on the bank's answer on a local or cloud model).

## 8. Targets in the brief that are NOT achieved (plain list)
| Brief target | Result now | Why it is not met |
|---|---|---|
| Extraction accuracy 95% | Not certified. Coverage of the 25 bank fields on unseen train documents: Tonbo RHP 17, Tonbo DRHP 16, HDB 13, Encube 12; hold-out 6 | The only reference labels are unverified drafts, so no accuracy figure counts. Statements where the label is printed apart from its numbers (Encube) and NBFC net worth (HDB) are missed. |
| Numerical accuracy 100% | 76 of 76 formula tests pass | Met on tests; the bank's own sample working differs in places and those differences stay in the cross-check. |
| Traceability 100% | 1,967 of 1,967 found values (100%) have their excerpt on the cited page, five real documents; cell box on 80.7% | Cell level for text-rule facts; correctness still needs verified answers. |
| Policy compliance | 16 rules tested; bank conflicts raised as exceptions | Rules that need the bank's own exposure figures say "Can't check yet" until a person enters them. |
| Productivity, 60% less time | Not measured | System time is about 16 s for the real 554-page RHP; review time needs a person with a stopwatch against the manual process. |
| Usability and audit | Screens load and render (checked with headless Edge screenshots); approve, correct and history exist | A person has not yet worked a deal end to end. |
