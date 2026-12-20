# Known limitations

What AURA-IPO cannot do well yet, with the numbers measured so far. Every number here comes from a file in `reports/`; the file is named next to it. Where something has not been measured, this page says so.

**Read this first: the answer sets are unverified drafts.** The expected values used to score extraction were prepared by the team and have not yet been checked line by line by a DCM analyst (`reports/scorecard.md`). Treat every accuracy figure below as indicative, not certified.

## Measured results

<!-- BEGIN_MEASURED_RESULTS -->
| Measure | Target | Measured | Source |
|---|---|---|---|
| Mandatory fields found on the development document (Tonbo) | 95% | 117/131 (89.31%) mapped disclosed (tonbo) | `reports/scorecard.md` |
| Page citation correct | 100% | 19/32 (59.38%) | `reports/scorecard.md` |
| Cell-level citation correct | 98% | not measured | `reports/scorecard.md` |
| Planted traps caught (synthetic) | 100% | 35 of 35 | `reports/quality_traps.md` |
| Prompt-injection traps passed (synthetic) | 100% | 6/6 (100.00%) (SYNTHETIC traps) | `reports/scorecard.md` |
| Section retrieval, recall at 6, all field cases | 0.95 | 0.9189; 0.9459 after re-ranking | `reports/evaluation_report.md` |
| Fields found on a second development document (HDB) | none set | 130 of 185 rows; 130 of 145 rows that have a field in the dictionary | `reports/evaluation_report.md` |
| Note sections covered in the sample note | 90% | 10.0% | `reports/evaluation_report.md` |
| Processing time, upload to four outputs | none set | 0.637 seconds (`measured_on: synthetic`); 18.785 seconds (`measured_on: local-tonbo`) | `reports/latency.json` |
| Time saved against manual work | none set | not measured | `reports/scorecard.md` |
<!-- END_MEASURED_RESULTS -->

The hold-out document (Harit) has not been scored: it is kept for one final, single run (`reports/scorecard.md`).

## Scanned pages and OCR

- The reader uses the PDF text layer first. Pages without one are routed to OCR and, on upload, read by RapidOCR after the text-layer fields are saved (ADR-0041). Every value found on such a page is marked "Read from a scanned page (check it)" and needs a person. OCR misreads symbols and digits (for example the rupee sign as `?`, `9.3%` as `9.396`). It is slow on a laptop CPU: the 4 scanned pages of the Harit DRHP took about 5.5 minutes. Tables are not read from OCR.
- There is no Hindi (Devanagari) recognition model in the kit; Hindi scans are read with the English model. Adding one needs approval (REMAINING_WORK A9).
- A page image cannot always be shown next to a value. The page-image route can return "not available" until the page source is wired to the vault; the screen says so.
- Subtotal rows with no label in the text layer cannot be named without guessing from position; 5 such rows remain on the HDB balance sheet (`reports/bench/unmapped_groups.md`).

## Metrics defined differently across documents

- Companies report the same idea under different names and bases (consolidated or standalone, restated or reported, full year or part year). The system keeps the basis and period with every value and refuses to compare values whose basis or period differ. The formula is then `BLOCKED`, not guessed.
- Lenders and non-lenders present different statements. Many lender lines have no field in the dictionary yet: 153 HDB rows remain unmapped (`reports/bench/unmapped_groups.md`).

## Unofficial market indicators

- Grey market premium and similar figures are not official. They are accepted only with a source name, an access time and a caveat. A snapshot without an access time is flagged "time missing", and a stale one is flagged "stale". The trap for this is caught (`reports/quality_traps.md`, `TRAP-W2-02`).
- The system does not fetch live market data.

## Policy that needs judgement

- Committed policy packs carry `TO_BE_MAPPED` clause references and synthetic thresholds. The real clauses live only in the private overlay folder (`POLICY_PACK_DIR`).
- A pack that has not been approved makes every rule `MANUAL_REVIEW` (`TRAP-W2-03`, `reports/quality_traps.md`).
- A rule whose input is missing, in conflict or stale, or which cannot be decided from numbers alone, is never scored by the system. It appears as `MANUAL_REVIEW` (the `on_missing`, `on_conflict` and `on_stale` settings in each pack) for a reviewer to decide.

## Peer comparison

- Peers are taken from the offer document's own comparison table. The system does not choose peers, adjust them, or fetch peer prices from a market source.
- Peer ratios are shown as printed; differences in their definitions are not reconciled automatically.
- Named peer P/E is read from the table by position. It was checked on five offer documents (5, 5, 6, 8 and 3 peers). A name is joined from its lines up to a line ending "Limited" or "Ltd."; a table laid out differently can give a wrong or partial name, so each value is a candidate for a person to accept.

## Section retrieval (RAG)

- Recall at 6 on the automatic field cases is 0.9459 across all pages and 0.9677 on pages inside the field's expected sections (target 0.95). The two misses are answer-key noise, not wrong sections: a lease table row named "Registered office" in the business chapter, and a GDP table row named "Industry". Search was not tuned to them.

## What the system will not do

- Give an investment recommendation or a buy, hold or avoid view.
- Approve, resolve a conflict, or set a verdict on behalf of a person.
- Send a document labelled `CONFIDENTIAL` or `RESTRICTED` to a cloud AI provider.
