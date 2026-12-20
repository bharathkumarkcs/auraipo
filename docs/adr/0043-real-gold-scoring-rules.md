# ADR-0043: Real gold files and scoring rules for the bank mandatory fields

Status: accepted (written before any real gold is scored)

## Context
The only gold today is a draft by one person for two documents (`eval/gold/`, DRAFT_UNVERIFIED). Accuracy on unseen documents needs person-verified gold from real public offer documents, and a scorer whose rules are fixed before anyone sees the numbers (ACCURACY_PLAN WS1).

## Decision
- One file per offer document in `eval/gold_real/<name>.csv`, columns: doc_sha256, dictionary_key, period, presence, value, unit, pdf_page, source, status, verified_by, note.
- `tools/gold/prefill.py` writes PROVISIONAL rows from the reader (value, page, and whether several pages print the same value). A person verifies each row on the page, sets VERIFIED and initials it. `tools/gold/check.py` refuses a VERIFIED row with no person, or a present row with no value or page.
- Only VERIFIED rows score. PROVISIONAL rows may train, never score. `eval/gold/*.csv` drafts are never edited.
- Values are normalised: money in INR million, shares as a count, per-share in INR, dates ISO, text as printed.
- Comparison: numbers as Decimal; text ignores case, spacing and the apostrophe glyph. Nothing else is fuzzy.
- presence NOT_IN_DOCUMENT_TYPE or BLANK_IN_DOCUMENT: the reader leaving it blank is a correct abstention; a value there is wrong. Abstention is never credited where the gold has a value.
- A wrong value counts double against a blank: accuracy = good / (good + missed + 2 x wrong). Precision = correct / filled. Coverage = filled / present rows. Page agreement is reported separately.
- Train, validation and hold-out (datasets/HOLDOUT.yaml, by company) are reported apart. Only hold-out numbers are quoted in public.

## Consequences
No accuracy number exists until a person verifies rows. Changing these rules later needs a new ADR, and any document scored under the old rules is re-scored.
