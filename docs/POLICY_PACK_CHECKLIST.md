# Policy Pack Verification Checklist

> **Note:** **Nothing in this repository is bank-approved.** The system will wire automated enforcement of these checks at policy-pack load / compliance run time.

Every rule in `policy/packs/*.yaml` must satisfy **all** items below before a pack can move out of draft / `PUBLIC_REFERENCE` into bank-approved status:

1. **Clause reference (`clause_ref`)**
   - Every rule with a numeric threshold or statutory requirement must carry a non-empty `clause_ref` matching an entry in `policy/sources/public_regulatory_sources.yaml` (e.g. `PUB.ICDR.R29_2`) or a mapped internal bank policy clause.
   - Unmapped bank appetite limits must be explicitly marked `TO_BE_MAPPED` (never invented).

2. **Quote status (`quote_status`, `quote_needs_person`, `quote_review_message`)**
   - Every `clause_ref` must be checked verbatim against the official source file (with recorded `sha256` and `https://` URL).
   - `LOCATED`: exact quote found in the official text (`quote_needs_person: false`).
   - `AMBIGUOUS`, `NOT_FOUND`, `TEXT_NOT_LOADED`, or `TO_BE_MAPPED`: must set `quote_needs_person: true` and `quote_review_message: "quote needs a person to check"`; the UI must surface this warning beside the rule, and an automated `PASS`/`FAIL` conclusion must not be treated as bank-approved.

3. **Unit & formula test**
   - Every rule key must have at least one passing unit test in `backend/tests/unit/policy/` covering `PASS`, `FAIL`, and (where applicable) `CONDITIONAL` / `MANUAL_REVIEW` using `SYNTHETIC` data and `Decimal` values only.

4. **Exact boundary test**
   - Every numeric comparison (`<=`, `<`, `>=`, `>`, `range`, `tiers`) must have an exact-boundary test at `threshold - epsilon`, `threshold`, and `threshold + epsilon` (verifying inclusive vs exclusive inequality, e.g., `120.00%` vs `120.01%`).

5. **Missing-input & stale-input behaviour**
   - Missing extracted fact -> `NOT_YET_TESTABLE` (`MISSING_INPUT`), never a silent `PASS` or `0` fallback.
   - Missing bank-only figure (`bank.*`) on a public pack -> `NOT_YET_TESTABLE` (`BANK_FIGURE_REQUIRED`).
   - Open conflict on an input -> `MANUAL_REVIEW` (`CONFLICT_OPEN`), never auto-resolved.
   - Unapproved pack or `PUBLIC_REFERENCE` pack -> conclusion blocked / labelled `"Public regulation reference, not bank-approved"` and `"draft for review, not investment advice"`.
