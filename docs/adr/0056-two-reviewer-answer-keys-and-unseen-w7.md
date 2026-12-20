# ADR-0056: Two-reviewer answer keys (no bank person) and the fresh unseen set W7

Status: accepted. Extends: ADR-0054 (unseen W6), ADR-0055 (AI fallback reader).

## Context
No person at the bank is available to check answer keys. Earlier keys had one AI reviewer (reading page text). One reviewer can share the reader's blind spots, and a key nobody else checked is a
weak base for an accuracy claim. The bank also asked for an unseen test in both modes.

## Decision
1. **Reviewer A** writes values from pypdfium2 page text into `eval/gold/specs_<set>/<stem>.txt`
   (formats: `static`, `fact`, `conflict`, `blank`, `not_in_type`) before any reader runs on the file.
2. **Reviewer B** is `LLM_MODEL_JUDGE` (`eval/gold/blind_judge.py`, prompt `key_judge.v1`). It is blind:
   it sees only the 4 best pages per field and writes its own values before any reader output exists.
3. **Agreement** (`eval/gold/key_agreement.py`). A key row counts only if A and B print the same value
   for the same key and period, and `build_verified_w5.build` anchors the value next to its label on
   the page. Matching allows format only, never a different value: commas, brackets, case, and a share
   count written inside a sentence ("Up to 5,00,400 Equity Shares"; a face value under 1,000 never
   counts). A two-value `conflict` row agrees when B gives either value. Everything else (a different
   value, B silent, B-only values) goes to `reports/key_disputes.md` for a person. Blank and
   not-in-type lines come from A.
4. **Label.** Every key built this way says "AI review (two independent reviewers), not a bank person".
   Older train/dev keys keep "AI review 1 (not a bank person)": B was run only on W7 and on Tonbo.
5. **W7.** Ten public offer documents (3 bank/NBFC, 3 SME, 4 mainboard) not in any dataset or the
   manifest. No scanned document could be found and keyed. Keys first, then `datasets/UNSEEN_W7.yaml`
   locked with `rules_sha256` (rule code and `fields/*.yaml`), `prompt_sha256` (AI prompt) and
   `keys_sha256`. `score_verified.py --split unseen_w7` refuses to run if either hash changed, and
   writes each mode's report once.
6. **Tonbo.** B was run on the Tonbo RHP and compared with its key (counts in
   `reports/tonbo_key_check.md`). The June 2026 quarter was added to the key through
   `eval/gold/build_verified.py` (never by editing a CSV). The bank analyst's note is compared by counts
   only (`tools/tonbo_key_vs_note.py`); no bank figure is copied.

## Results (with denominators)
- Agreement on W7: 184 of 217 reviewer-A rows (84.8%); 184 anchored rows are the key. Most disputes:
  B silent (it was not shown the right page), or a different definition (contingent liabilities total
  vs a sub-total; total vs owners' share).
- W7 rules only: 167/184, recall 90.8% (95% Wilson 85.7-94.2%), precision 99.4% (167/168).
- W7 AI-assisted: 173/184, recall 94.0% (89.6-96.6%), precision 99.4% (173/174), 0.0083 USD per document.
- Wrong values shown: 1 in each mode (a legal name), 0 of them carrying a doubt flag.
- Tonbo (training): 30/30 in both modes; B agreed on 22 of the 22 rows it was asked.

## Changes after W7 was scored (recorded, not hidden)
These came from the Tonbo walk-through (the training document), not from W7 results. They change rule
code, so W7 now counts as burnt: its locked numbers above stay the unseen result.
- `second_reader` reads a "period ended June 30, 2026" + "year ended March 31," / "2026 2025 2024"
  header as four columns (`periods.header_dates`). Before, it found two dates and lined them up with
  the last two numbers, which raised false disagreements.
- Conflict members are matched to stored candidates by period date (`candidate_store.same_period`).
  Before, the stored `FULL_YEAR:` key never matched, so second-reader, footing and cross-check conflicts
  had no candidates and a reviewer could not resolve them.

- The second reader now takes the smallest header window above a table that gives one date per column
  (a paragraph naming the years no longer reorders them), and matches stored 1-based pages.
- Development pool after these fixes: train+dev 285/285, DEV2 203/225, W6 231/247 (no regression).

## Consequences
Keys no longer depend on one reviewer, and disputes are visible. Two AI reviewers can still share a
mistake; a person checking `reports/key_disputes.md` and a sample of agreed rows is the next step.
