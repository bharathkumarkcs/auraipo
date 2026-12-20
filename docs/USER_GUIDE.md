# DCM analyst guide — AURA-IPO Web Workbench

This guide describes the screens in `web/app/` and how each connects to the live FastAPI backend (`web/docs/API_NEEDS.md`). **AI reads. Code calculates. Humans approve.** Content marked `SYNTHETIC`, `time missing`, or `route not available` must never be treated as an approved RHP figure.

The screens use plain names. The left menu follows four steps: 1 Upload, 2 Facts, 3 Checks, 4 Download. Each screen has a "Next" line saying what to do. Pages for specialists (history and audit, quality scorecard, system health, roles and sign-in, licences) sit in the **Advanced** group at the bottom of the menu. Every page is a draft for review, not investment advice.

## 1. Roles and sign-in (`/role/`, under **Advanced**)

1. Sign in via **Session Login** (`POST /api/v1/auth/login`) using a seeded human user (`u-maker`, `u-checker`, `u-approver`, `u-policy`, `u-admin`, `u-auditor`). This sets an `HttpOnly; SameSite=Strict` signed session cookie.
2. Note that `u-ai` (`AI_ACTOR`) has no password login and stays read-only across all write endpoints (`403 AI_ACTOR_FORBIDDEN`).
3. Only when `ALLOW_ACTING_USER_HEADER=true` (local demos and tests) does the **Demo Role Switch** (`X-Acting-User` header) work without a cookie.

## 2. System health (`/health/`, under **Advanced**)

1. Inspect `/healthz`, `/readyz`, `/metrics`, and `/alerts`.
2. Confirm queue depth, failed/stuck job counts, audit hash-chain status, and active AI mode (`off` in deterministic offline mode).

## 3. Home (`/`), Deals (`/deals/`) and Upload document (`/deal-room/`, step 1)

1. Create deals using `POST /api/v1/deals` and choose the board/template (`MAINBOARD Template` or `SME Template`). List deals with `GET /api/v1/deals`.
2. Upload offer PDFs in **Upload document** or from the Home upload panel (`POST /api/v1/deals/{id}/documents`), verify checksums/metadata, enqueue extraction (`POST /api/v1/documents/{doc_id}/extract`), and poll job status (`GET /api/v1/jobs/{job_id}`).
3. Market data snapshots (`POST/GET /api/v1/deals/{id}/snapshots`) are recorded and listed in the Evidence Map once a deal is loaded. Each shows its source, access time and a fresh, stale or time-missing label from the server. `PATCH /api/v1/deals/{id}` updates board, policy pack and template.

## 4. Review facts (`/evidence-map/`, step 2), formerly Evidence Map

1. Load extracted field trees (`GET /api/v1/deals/{id}/evidence/fields`) and candidates (`GET /api/v1/deals/{id}/evidence/fields/{field_key}/candidates`).
2. Humans accept (`accept`), override with a mandatory >= 10-character reason and source (`correct`), or mark `Not available` (`not-available`). Fields outside applicability display `Not applicable`.
3. After an override, click **Regenerate draft files** (`POST /api/v1/deals/{id}/outputs/all`) and review the updated deal versions list (`GET /api/v1/deals/{id}/versions`).
4. Market data displays access time or `time missing` with `stale` checks. Four provenance badges label every item: `verified fact`, `system calculation`, `AI narrative`, `reviewer judgement`.

## 5. Facts that disagree (`/conflict-court/`), formerly Conflict Court

1. Load deal conflicts via `GET /api/v1/deals/{id}/conflicts`, compare all retained candidates, choose one candidate, enter a reason (>= 10 characters), and submit (`POST /api/v1/conflicts/{conflict_id}/decision`).
2. Both candidates remain stored in `conflict_decisions`; `u-ai` controls are disabled.

## 6. Numbers and checks (`/calculations/`, step 3), formerly Calculation Sheet and Policy

1. Switch `floor`/`cap`/`final` price basis, trigger calculations (`POST /api/v1/deals/{id}/calculations/run`), inspect metrics (`GET /api/v1/deals/{id}/metrics`), and inspect operand lineage (`GET /api/v1/metrics/{metric_id}/lineage`).
2. Load policy packs (`GET /api/v1/policy-packs`) and run compliance (`POST /api/v1/deals/{id}/compliance/run`). Unapproved packs show `"unapproved pack, all manual review"`, along with `clause_ref`, `approved_by`, verdict, and reviewer note. Choose **AU_IPO_MAINBOARD_PUBLIC** (or **AU_IPO_SME_PUBLIC**) in the pack box to run the public regulation checks; each row then shows its official source.

## 7. Things to fix (`/exceptions/`), Download (`/outputs/`, step 4), History and audit (`/audit/`)

1. Filter exceptions (`GET /api/v1/deals/{id}/exceptions`) by category, severity, and status; resolve open items with >= 10-character reason (`POST /api/v1/exceptions/{id}/resolution`); export Document, Sheet, or Audit downloads (`GET /api/v1/outputs/{id}/download`).
2. Check six readiness gates (`GET /api/v1/deals/{id}/readiness`). Final export remains locked while any gate is `OPEN`. Record formal MAKER/CHECKER/APPROVER sign-offs (`POST /api/v1/deals/{id}/reviews`).
3. Verify audit hash chain (`GET /api/v1/deals/{id}/audit/verify`), execute workflow transitions (`POST /api/v1/deals/{id}/transition`), inspect versions (`GET /versions`), compare diffs (`GET /diff`), and run point-in-time replay (`POST /replay`).

## 8. The preloaded sample deal and the page guides

Every working page now opens with a short **What this page is for** panel: what the page does, the steps, and what the sample deal shows there. **Hide guides** turns the panels off in this browser; **Show what this page is for** brings them back.

To try every page with real public data, load the sample deal into a local demo server:

1. Fetch the public sample PDFs: `python tools/fetch_samples.py` (they stay out of git).
2. Start the server with the local demo setting `ALLOW_ACTING_USER_HEADER=true`, then run `python tools/demo_preload.py --base http://127.0.0.1:8000`.
3. Choose **Tonbo Imaging (sample walkthrough)** in the deal box at the top.

The script talks only to a server on this computer (`127.0.0.1` or `localhost`) and acts as the analyst. It uploads the offer document and the price band advert, reads them, and accepts only the key facts where every reading agrees; each acceptance is labelled as done by the preload script, and a person must still check it. It saves one `SYNTHETIC` market snapshot, runs the numbers and the bank checks, and builds the five draft files. If the server is busy, it waits and tries again; `--deal <id>` continues a sample deal that was stopped halfway.

What the sample shows, and why some items stay open:

- Numbers that work out: EBITDA, EBITDA margin, profit margin, book value per share, P/E at the top price (78.83, as printed in the advert) and market value at the top price (as printed in the advert).
- Numbers that say "Can't work out yet" need the bank's own figures (limits, existing holding, purchase price) or a fact not yet accepted. These are never filled in by the system.
- Return on net worth stays blocked: it would mix a full-year profit with a balance on one date, which the period rule does not allow.
- Bank checks show "Can't check yet" where the policy pack has no bank limit (`TO_BE_MAPPED`), and the pack is not approved, so every result is a draft for review.
- The script runs the checks twice: with the default pack, then with the **public regulation pack** (`AU_IPO_MAINBOARD_PUBLIC`), which the page shows. Its rules come from official SEBI, SCRR and RBI texts. Open a row to see the document, the clause, its exact words and a link. The badge says **Public regulation reference, not bank-approved**: a pass means the public rule is met, not that the bank approves. On the sample, the price band, minimum application, employee discount, anchor bidding day, minimum public offer, anchor share of the QIB portion (60%, limit 60%) and employee quota (0.02%, limit 5%) checks pass. The eligibility route ("Regulation 6(1)") is shown for a reviewer to confirm. Rules that need the bank's own figures (Tier 1 based limits) say "Can't check yet: needs the bank's own figures". Full list: `docs/policy/PUBLIC_REGULATORY_BASIS.md`.
- **The bank's own figures** (on Numbers and checks, under the public pack): a maker or checker types the bank's percentages (holding in the issuer, capital market exposure, single and group exposure, each as a share of the bank's capital) with an as-on date, then runs the checks again. The date cannot be in the future or older than the last entry. Every save is a new dated record in the audit trail with who entered it; the AI cannot enter figures (ADR-0040).
- **The draft note** fills company profile, key financial numbers (full year), shareholding, peer P/E (highest, lowest, average) and anchor lines from accepted facts only. Each line names its page. A fact that is not accepted leaves its line out.
- **Named peers**: the peer comparison table is read by position, so each listed peer's P/E appears as its own fact (for example `peer.<name>.pe`) for a person to accept.
- **Scanned pages**: pages with no text layer are read by OCR after the rest of the file, so the first facts appear without waiting. Their facts show the reader "Read from a scanned page (check it)". OCR can misread digits and symbols; check each one against the page. An administrator can turn OCR off with the `OCR_ENGINE` setting.
- The Numbers and checks, Home and Download pages read back the latest stored check run and drafts (`GET /api/v1/deals/{id}/compliance-runs/latest`, `GET /api/v1/deals/{id}/outputs`), so work done by the script or in another browser is shown.
