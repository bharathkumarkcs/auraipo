# Manual browser checklist

Run the app locally (`python run.py`) and sign in at `/role/` before walking through each route.

## Sign-in and role check

1. Open `/role/` and sign in with a seeded account (for example `u-maker`) or enable the demo acting-user header when running locally.
2. Confirm the top bar shows the signed-in user, role badge, AI status banner, and the six readiness gate pills.
3. Switch to `u-ai` and verify write buttons are disabled or return `403`.

## Route walkthrough

| Route | What to check |
|---|---|
| `/` and `/deals/` | Load live deals, create a deal, update `board` / `policy_pack_id` / `template_id`, and run audit lookup + `Verify Chain`. |
| `/deal-room/` | Upload a small public PDF (or check validation error on non-PDF), trigger extraction, and watch job status. |
| `/evidence-map/` | Load the field tree, select a field, inspect candidates and field lineage (`v1 -> v2`), accept or correct a value with a 10+ character reason, and test the 554-page viewer keyboard navigation. |
| `/conflict-court/` | Load conflicts, select a candidate with keyboard arrow keys, verify a short reason (< 10 chars) is rejected, and resolve with a 10+ char reason. |
| `/calculations/` | Run calculations, inspect formula operand lineage, and run a policy pack check. |
| `/exceptions/` | Filter exceptions by category and severity, check the six readiness gates, and verify gate status text. |
| `/outputs/` | Generate draft outputs, verify final outputs stay locked while any gate is open, and download an output. |
| `/audit/` | Inspect hash-chained audit events, verify the chain, and test replay / deal versions. |
| `/scorecard/` | Confirm the unverified-draft banner and measured numbers render without error. |
| `/role/` | Check the People, What each role can do, Sign in and Admin settings tabs; Act as switches the person. |
| `/sample-deal/`, `/terms/`, `/privacy/`, `/licences/` | Confirm public-mode pages are read-only and contain no external host requests. |

## Keyboard and readability check

1. Tab through forms, buttons, and table controls on `/evidence-map/`, `/conflict-court/`, `/calculations/`, and `/exceptions/` and confirm visible focus outlines.
2. Confirm tables scroll horizontally inside `.table-wrap` without clipping at 1280px and 1920px widths.
