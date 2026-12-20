# Usability & Auditability Session Script (Target 7, 30 Minutes)

This script guides a 30-minute live session with a bank reviewer to test **Target 7 (reviewer can correct, approve, regenerate, and inspect history)**.
Do not invent results. Record what the reviewer actually did, where they hesitated, and whether each task succeeded.

## Session metadata

| Field | Value |
|---|---|
| Reviewer (name & role) | |
| Facilitator | |
| Deal used (e.g., SYNTHETIC or named test deal) | |
| App URL & build | `http://127.0.0.1:8000` |
| Duration (target: 30 min) | Start: ________  End: ________ |

## Ground rules

- Ask the reviewer to think aloud. Do not guide them to buttons unless they are stuck for more than 60 seconds (note any hint given).
- Confirm the AI account (`AI_ACTOR`) is read-only and never approves or sets a verdict.
- Every generated artefact must carry **"draft for review, not investment advice"**.

## One-page facilitator checklist

- [ ] Start local server (`python run.py`) or static preview and verify `http://127.0.0.1:8000` loads.
- [ ] Confirm `AI_ACTOR` is available in the role switcher and `SYNTHETIC` / test deal is selected.
- [ ] Confirm `tools/active_time.py` is ready if timing active review steps.
- [ ] Prepare blank stopwatch / timer and note sheet; do not prompt the reviewer for 60s if they pause.
- [ ] Verify all 9 checklist items below are scored `Pass` or `Fail` with verbatim friction notes.
- [ ] Record final Target 7 pass/fail line below without inventing results.

## Pass line for Target 7

- **Target 7 passes** if and only if a real reviewer completes **all** of: (1) inspects printed value with unit beside stored value, (2) corrects a value with a mandatory reason, (3) observes dependents marked `"needs re-review"` and recomputes only dependents, (4) inspects changed rules, (5) regenerates draft outputs (`"draft for review, not investment advice"`), (6) approves with maker-checker separation (`AI_ACTOR` blocked), and (7) verifies history and the intact audit chain — with **0** unrecovered blockers.

## Blank session results table (to be filled live; never invent results)

| Reviewer | Role | Deal | Tasks completed (of 5) | Checklist items passed (of 9) | Target 7 Pass / Fail | Notes |
|---|---|---|---|---|---|---|
| | | | | | | |

## Tasks (30-minute plan)

### Task 1 — Orientation & role check (3 min)
1. Open the app, select the deal, and inspect the top bar (six readiness gate lights, AI status banner, role switch).
2. Switch briefly to `AI_ACTOR` and confirm write actions are disabled (read-only), then switch back to a human reviewer role (`MAKER` / `CHECKER`).

### Task 2 — Inspect printed vs stored value & correct a fact (7 min)
1. Open **Review facts** (`/evidence-map/`).
2. Expand one financial fact and verify both **As printed (with unit)** and **Stored value** are visible, along with the source page and quote.
3. Click **Show on page** to open the page viewer and verify the citation overlay.
4. Change the value with a reason (>= 10 characters) and click **Save new value**.
5. Observe that dependent metrics show **Needs re-review**.

### Task 3 — Recompute only dependents & inspect changed rules (7 min)
1. Click **Recompute dependents only** and confirm only the affected formulas are recomputed.
2. Open **Numbers and checks** (`/calculations/`) and verify the updated metric values and any **Rules changed since previous run** summary.
3. Open a policy rule detail and inspect its official clause, exact quote, and link.

### Task 4 — Resolve a conflict & regenerate drafts (6 min)
1. Open **Facts that disagree** (`/conflict-court/`), inspect both candidates, and record a decision with a rationale (confirming both values are retained).
2. Open **Download** (`/outputs/`), click **Build all drafts** (or **Regenerate draft files** from Review facts), and confirm the draft notice **"draft for review, not investment advice"**.

### Task 5 — Sign-off & audit history (7 min)
1. Open **History and audit** (`/audit/`).
2. Inspect **All actions**, verify **Record untouched** (`audit/verify`), open **Versions**, and compare two versions (**Compare versions**).
3. Under **Sign-off**, submit as Maker, then switch to Checker (a different user) and sign as checked. Confirm a Maker cannot approve their own work.

## Target 7 Success Checklist

| # | Criterion | Pass / Fail | Reviewer notes / friction |
|---|---|---|---|
| 1 | Printed value with unit is shown beside stored value | `[ ] Pass  [ ] Fail` | |
| 2 | Reviewer can correct a value with mandatory reason | `[ ] Pass  [ ] Fail` | |
| 3 | Changing a value marks dependents as "needs re-review" | `[ ] Pass  [ ] Fail` | |
| 4 | Recompute updates only dependent formulas | `[ ] Pass  [ ] Fail` | |
| 5 | Policy checks show which rules changed after recompute | `[ ] Pass  [ ] Fail` | |
| 6 | Reviewer can regenerate draft outputs without overwriting source | `[ ] Pass  [ ] Fail` | |
| 7 | Reviewer can approve (with maker-checker separation; AI cannot approve) | `[ ] Pass  [ ] Fail` | |
| 8 | History shows full lineage, version diff, and valid audit chain | `[ ] Pass  [ ] Fail` | |
| 9 | Copy retains "draft for review, not investment advice" | `[ ] Pass  [ ] Fail` | |
