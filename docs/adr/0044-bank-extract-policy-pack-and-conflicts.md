# ADR-0044: Bank policy pack read from the bank's extract, limits, and conflicts in the pack

Status: accepted

## Context
The bank's Investment Policy arrived only as a scanned extract. Its words are read by OCR and no person at the bank has confirmed them yet. The brief asks for the seven mandatory checks (rating, post-issue market cap, profitability, free float, bank holding, industry/group allotment, stop loss) and the limits (limit, utilisation, headroom) against the bank's own policy. The bank's pack also disagrees with itself in places (for example the profitability years, and the existing exposure figure). The Spec's pack statuses (DRAFT, APPROVED, BRIEF_STATED, PUBLIC_REFERENCE) have no state for "the bank's words, not yet confirmed": a DRAFT overlay sends every rule to manual review and shows nothing, and APPROVED would claim a confirmation that has not happened.

## Decision
- New pack status `BANK_EXTRACT`, allowed only for a local overlay pack (`POLICY_PACK_DIR`, git-ignored). Its rules are tested and each shows pass, fail, conditional, manual review or not yet testable. The deal status is always MANUAL_REVIEW: unconfirmed policy words never give an automated conclusion. When the bank confirms, the pack file gets `approved_by` (a person other than the author) and becomes APPROVED.
- Every `BANK_EXTRACT` rule carries a clause reference (policy page as printed) and a `quote` of the policy words. The words stay in the local pack only.
- `alternatives`: when two sources in the pack disagree, the rule lists each reading with a label. The engine tests every reading and shows all results, then returns MANUAL_REVIEW with reason POLICY_CONFLICT, even when the readings agree. It never picks one. The exception report lists it as CONFLICTING (POLICY_SOURCE_CONFLICT) for the checker.
- `limit`: a rule may define an amount limit (base figure x percent, or a fixed amount), the inputs already used and the proposal. The result gives limit amount, used, headroom before and after the proposal and utilisation; it fails when headroom after the proposal is negative. Conflicting readings keep their own limit figures.
- `proxy_note`: a rule tested on a stand-in input (for example offer shares for free float before allotment) gives CONDITIONAL (PROXY_INPUT) instead of PASS.
- After-allotment rules may show a preview (`preview_input`): the bank holding if the whole application were allotted, and the subscription multiple that keeps it within the limit. Stop-loss rules show the loss amount and trigger price from a reference price (`reference_input`).
- Bank figures may be rupee amounts (`*_rs`), share counts (`*_shares`) or percentages. All are entered by a person through the audited bank-figure route (ADR-0040). A missing bank figure gives NOT_YET_TESTABLE (BANK_FIGURE_REQUIRED). The approval route (committee, final approver, deviations) comes from the pack when it gives one.

## Consequences
The checks page and outputs show the bank's own rules with page and words, while the deal can never read as compliant until a person at the bank confirms the pack. Conflicts stay visible until the bank answers. Values from the bank's pack never enter tracked files; tests use SYNTHETIC packs.
