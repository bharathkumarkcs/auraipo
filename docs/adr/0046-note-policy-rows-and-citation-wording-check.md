# ADR-0046: Policy rows in the IC note, and the wording check on citations

Status: accepted (phase F3)

## Context
The bank's sample note lists limits, regulatory limits, the proposal, current exposure and policy
guidelines as tables. Our note had empty sections for them. The wording guard also read the names of
policy clauses (for example a clause about a credit grade) as advice wording, and its number check
accepts only one evidence block per sentence.

## Decision
1. The note's policy tables list one row per rule or bank figure, each row its own claim that cites its
   policy clause (`note_policy_sections.py`). Amounts are shown in crore. A claim may carry several
   evidence blocks (`Claim.block_ids`); every figure in the text must match one of them.
2. When two readings of a clause disagree, the row names both by order (first, second) in the text and
   puts their full labels in the citation. The row never picks one; its result is manual review.
3. The post-render wording check ignores the citation part of a rendered line (file or clause names).
   The sentence itself is still checked, so advice wording in prose still fails.
4. Narrative sections (business overview, strategies, strengths, risks, other directors) keep their
   placeholder for an AI draft (phase F5) and a blank "Reviewer to write" row. A blank reviewer row does
   not count a section as filled.
5. The workbook sheets "Policy Tests" and "Limits and Headroom" are filled from the stored results
   (amounts in crore, as numbers); the working's allocation and application tables wait for the
   category percentages to be extracted.

## Consequences
Section coverage on the sample deal measures what evidence fills, not what has a row. The citation
exemption is narrow (the pattern is the system's own citation format).
