# ADR-0047: Summary-table reader, "scope not stated" label, and an AI-reviewed answer key

Status: accepted

## Context
Abridged prospectuses (common for SME issues) print one "Summary of Restated ... Financial
Information" table instead of full statements. The reader found no statement pages in such a
document. Separately, no bank person has labelled any answer key, so accuracy had no honest measure.

## Decision
1. A new statement type `summary` (title match in `statements.py`, page match in
   `pipeline.STATEMENT_TITLE`, label rules in the `summary:` section of
   `fields/label_rules_financials.yaml`). The column whose date differs from the shared year end is a
   stub; net worth columns are point-in-time. Only lines printed as one clear label are mapped. Lines
   with no dictionary field (total borrowings, return on equity) stay unmapped, not guessed.
2. Contingent liabilities with no stated scope are filed with the label "scope not stated" and are
   not treated as consolidated or standalone.
3. Cash-flow and profit columns headed "as at" are typed by the shared year end (`flow_period_kinds`).
4. Accuracy is scored against `eval/gold/verified/` and `eval/gold/verified_holdout/`: each answer
   was read off the printed page by one AI reviewer and anchored to the pages where the label prints
   the value. A row is correct only when value, period and page all match. This is NOT a bank-verified
   key and is labelled so in every report. The hold-out file was scored once; its result stands.

## Consequences
The train-document score is not evidence of accuracy on unseen documents (rules were written with
them in view). The hold-out and the Monomark validation split are the honest numbers. A person at the
bank checking the key remains the only way to turn this into a bank-grade figure.
