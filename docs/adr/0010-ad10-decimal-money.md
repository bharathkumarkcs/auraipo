# AD-10: Decimal everywhere for money and ratios

- **Status:** Accepted
- **Source:** Spec Section 6.4 (AD-10), BR-04

## Decision
Money = Decimal strings in JSON and NUMERIC in the database. Floats are forbidden in the calculation path (BR-04); an AST lint test enforces it.
