# AD-14: Page router counts single LETTERS, not single characters

- **Status:** Accepted
- **Source:** Spec Annex D.3 (page router); finding from the P2 robustness run on a 546-page DRHP

## Context
Rule D.3 sends a page to OCR when more than 35% of its words (at least 20 words) are one
character long. The rule was meant to catch broken font maps that split words into letters
("T h e  c o m p a n y"). On a 546-page SME DRHP it sent 24 pages to OCR; 20 of them have a good
text layer. They are financial tables whose cells are single digits, minus signs and brackets.
Only 4 were real scans (3 characters of text, images covering over half the page).
OCR on a clean text layer is slower and less accurate than the text layer.

## Decision
`single_char_word_ratio` counts only one-character words that are letters (`str.isalpha()`).
Digits, signs and brackets no longer count. All other D.3 thresholds are unchanged. Real scans
still go to OCR through the "few characters and large image" rule; letter-by-letter text still
goes to OCR through the single-letter rule.

## Consequences
- Numeric tables with a readable text layer stay DIGITAL.
- The rule is generic: no company name, value or page number is used.
- Tests: `tests/unit/reading/test_router_numeric_tables.py` and T-OCR-06 (unchanged).
- Risk: a scan whose bad text layer is all digits would be missed. The other D.3 rules and the
  extraction checks (footing, cross-check) still catch wrong numbers. Marked UNSURE.
