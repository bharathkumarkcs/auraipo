# Reviewer Workflow End-to-End Check (Target 7)

Checked against the `web/` static export (`web/out/`) on `SYNTHETIC` data and the `web/tests/` suite.
This check verifies the UI, state transitions, validation guards, and accessibility without a live backend server; live HTTP persistence requires running `python run.py` and a real reviewer session (`docs/run_sheets/usability_session.md`).

| Step | Expected | Observed | Pass / Fail |
|---|---|---|---|
| 1. Printed value & unit beside stored value | Review facts shows both the printed value with unit and the stored canonical value | `EvidenceMapView.tsx` and `FactDetail` display `As printed (with unit)` and `Stored value` side-by-side (`target7_review_flow.test.mjs` passes) | Pass |
| 2. Correct a value with reason | Valid correction (>= 10 chars live, >= 5 chars synthetic) saves and updates status | `EvidenceMapView.tsx` (`saveEdit`) and `SyntheticFacts.tsx` (`canCorrectField`) validate reason length and update state | Pass |
| 3. Rejected edit leaves old value | Short/empty reason or invalid input does not overwrite the accepted value | Submit button disabled when reason is short (`!reasonOk`); failed API call in `act()` leaves `groups` unchanged (`review_workflow_a11y.test.mjs` passes) | Pass |
| 4. Dependents show "needs re-review" | Changing an input marks downstream metrics stale as `"needs re-review"` | `EvidenceMapView.tsx` and `CalculationSheetView.tsx` render `"needs re-review"` / `"Needs re-review"` badges for `STALE` metrics | Pass |
| 5. Only dependents recompute | Recompute sends only affected `formula_id`s to `/calculations/run` | `dependentFormulasForField` scopes `formulas` to affected + transitive formulas (`target7_review_flow.test.mjs` passes) | Pass |
| 6. Changed rules are listed | Re-running policy checks lists which rules changed verdict or reason | `diffComplianceRules` compares previous vs new run and renders `"Rules changed after recompute"` / `"Rules changed since previous run"` | Pass |
| 7. Approve (AI never approves) | Human roles can sign off; `AI_ACTOR` is read-only and never appears as approver | `isReadOnlyAi` disables sign-off/accept/edit/recompute/regenerate buttons; synthetic audit events use `u-maker` and `u-checker` only | Pass |
| 8. Regenerate draft outputs | Reviewer can rebuild drafts without overwriting source; copy retains `"draft for review, not investment advice"` | `EvidenceMapView.tsx` (`handleRegenerate`) and `OutputsView.tsx` (`handleBuild`) rebuild drafts and display `"draft for review, not investment advice"` | Pass |
| 9. View history & audit chain | Audit chain verification message (`Record untouched`) and version history are visible | `AuditView.tsx` displays `Record untouched` (`Every link checks out` when valid) and `All actions` / `Versions` / `Compare versions` | Pass |
| 10. Keyboard, labels, contrast | Keyboard-only navigation (`Enter`/`Space` on rows, `:focus-visible`, skip link), accessible names on all controls, WCAG AA contrast >= 4.5:1 | `p11_4_accessibility_and_hosts.test.mjs` and `review_workflow_a11y.test.mjs` pass | Pass |
