# ADR-0045: Companion document layouts, OCR fallback and cross-document check

Status: accepted (phase F2)

## Context
The bank's public inputs are companion documents (exchange issue page, post-anchor parameters,
anchor allocation letter, rating rationale, price-band advertisement). Their published layouts print a
label then a value with no colon, the anchor letter is a numbered table, and the advertisement is a
scan. The labelled readers of the earlier phases found almost nothing in them.

## Decision
1. Add layout readers (`companion_layouts.py`, `anchor_letter.py`) that run after the labelled readers
   and fill only fields still NOT_FOUND. They use no company names (D7).
2. Anchor concentration (top 5, top 10), investor count, mutual fund and insurer shares are calculated
   from the table only when its rows foot to the printed total. The quote says "calculated from the table".
3. Six new dictionary keys for anchor facts (218 fields). Each has a synonym, as extension fields require.
4. A scanned companion page (fewer than 40 readable letters and digits) goes through OCR; its rows carry
   the flag `OCR_TEXT` and reader "OCR", so a person reviews them. A lead manager or registrar value made
   of run-together words (a word over 30 characters) is not offered.
5. Values from the offer-document pipeline (reader "A") for a fixed list of issue-term keys join the
   source-hierarchy check, so a disagreement with an exchange page is an exception showing both values and pages.
6. The advice-word guard no longer reads the dictionary key `rating.grade` as advice; prose with "rating" still fails.

## Consequences
Spec Section 6 lists 212 fields; the dictionary now has 218. The guard change is narrow (a key such as
`rating.x` only) and covered by tests for both outcomes.
