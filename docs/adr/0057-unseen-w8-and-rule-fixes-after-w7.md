# ADR-0057: Rule fixes after W7 and the fresh unseen set W8

Status: accepted. Extends: ADR-0056 (two-reviewer keys, unseen W7).

## Context
W7 was scored once (rules only 167/184, AI-assisted 173/184). Looking at its misses makes W7
development data, so any number after a fix needs a new unseen set.

## Decision
1. **Generic fixes from W7 misses** (each with a SYNTHETIC test first, no company names):
   - a label printed just below its own amounts (vertical overlap) stays on that row; the "Basic"
     and "Diluted" EPS rows no longer slide one row down (`table_reader._build_drafts`);
   - "Loss for the year/period" is profit after tax for a loss-making issuer (whole-label pattern);
   - "Net cashflows from operating activities" (one word) is operating cash flow;
   - "Fresh Issue Upto" (one word) gives the fresh share count;
   - an issuer name line that starts with a space is still read, and a mixed-case
     "... Private Limited" beside a CIN (a lead manager or registrar) is never the issuer.
   Development pool unchanged (train+dev 285/285, DEV2 203/225, W6dev 231/247). W7 as development
   data (`--split w7dev`): 179/184.
2. **W8**: nine public main-board offer documents (DRHP / UDRHP-I filed with SEBI, Oct-Dec 2026), in
   no dataset and not in the manifest before this round. Same two-reviewer method as ADR-0056.
   The comparator also accepts the key's own unit written out ("Rs 87,087.90 million" for an
   INR_MILLION row) and a share count after "Up to" without the word "Equity"; a lost sign still
   disagrees. Agreement: 164 of 207 reviewer-A rows (79.2%). The W7 key was not rebuilt.
3. **Lock**: `datasets/UNSEEN_W8.yaml` holds rules, prompt and key hashes. `score_verified.py
   --split unseen_w8` now checks all three (`lock_refusal`, `rules_hash.keys_hash`), and writes each
   mode's report once.

## Results (scored once, 164 keyed rows, 95% Wilson intervals)
- Rules only: 138/164, recall 84.1% (77.8-88.9%), precision 92.6% (138/149).
- AI-assisted: 143/164, recall 87.2% (81.2-91.5%), precision 92.9% (143/154), 0.0113 USD per document.
- W7 + W8 pooled first looks: rules only 305/348 = 87.6%; AI-assisted 316/348 = 90.8%.
- The 95% target is not met on unseen documents. Most W8 misses: contingent liabilities (no total
  found, or a summary table the reader did not read) and net worth where the document prints both
  total equity and a separately defined net worth.

## Consequences
W8 is now burnt. The next accuracy claim needs another fresh set.
