# ADR-0052: EPS, contingent-liability, period-header and cover-wording rules (Lane 1, wave 5)

Status: accepted. Deviates from: Spec Annex A reading rules, which name one printed place per field.

## Context
The sealed hold-out (burnt) showed 163 of 179 rows (91.1%). Causes: diluted EPS not read (7 rows),
contingent liabilities (3), a cash-flow figure from the wrong year (3), legal name, fresh-issue amount
and lead-manager list (3). All fixes are general layout rules; no company name or bank value is used.

## Decisions
1. **EPS from every place SEBI requires it.** A merged "Basic and Diluted" row gives both keys (one
   printed figure, read twice, same page). Column-reference letters such as "(E = A/C)" and "(in INR)"
   are stripped before label matching. A per-share block (Basic and Diluted rows, no statement marker)
   is read as a summary table. New module `app/extract/eps_text.py` reads the issue-price table (one
   row per period) and the accounting-ratio table (wrapped labels and headers) from page text; it
   returns a value only when the printed value count equals the period header count. A combined row on
   a pre-bonus basis stays unmapped.
2. **Contingent liabilities.** New module `app/extract/facts_contingent.py`. A total printed inside
   the contingent block is the answer. A grand total after a commitments block counts only when every
   commitment line is nil. Without a usable total, the Schedule III sub-heads are added and the result
   is labelled "calculated, for review" (flag `CALCULATED_FOR_REVIEW`, basis and excerpt say so). An
   unrecognised row, or an amount that does not fit the period columns, stops the calculation.
   Nothing printed gives nothing. The unit is read from the table (lakh, million, crore), no longer
   assumed.
3. **Period headers.** `app/reading/periods.py` accepts abbreviated months, hyphen or slash dates
   with two-digit years, starred days and starred years. Tests cover headers split over several lines,
   stub columns, starred years and "Year ended" with the date on the next line.
4. **Cover wording.** A revised Fresh Issue size replaces the original (the quote keeps the word
   "revised"). A legal name that wraps over two lines is joined only when the joined name is printed
   on one line elsewhere in the document. Mixed-case legal names, lead-manager heading variants and
   their end markers are accepted, and a manager printed twice is listed once.

## Consequences
- Train 99 of 99 and dev 181 of 181 hold (dev is the fix set: in-sample, not an unseen number).
- New sealed set scored once after a rule freeze: 144 of 225 rows (64.0%, interval 57.5% to 70.0%), precision 82.8%. No 95% claim is made.
- A failed cross-check (`crosscheck.py`) now flags the candidates (`CROSS_CHECK_FAIL`), caps their confidence and opens a `CROSSCHECK` exception. No value is changed silently.
