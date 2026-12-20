# Independent Review & Maker-Checker Protocol

> **Important:** **Nothing in this repository is bank-approved.** Every policy pack, threshold, and workflow output is a draft for review, not investment advice, until a bank's own governance body formally approves it.

This checklist translates **SR 11-7** (*Supervisory Guidance on Model Risk Management*, Federal Reserve / OCC) and **RBI** model-risk & four-eyes expectations into a practical protocol that a small team with no extra budget can run.

## 1. Sources

- Federal Reserve / OCC, *Supervisory Guidance on Model Risk Management* (SR 11-7): https://www.federalreserve.gov/supervisionreg/srletters/sr1107a1.pdf
- Reserve Bank of India (RBI), *Guidance on Regulatory Principles for Model Risk Management* (Draft / Final regulatory principles for Regulated Entities): https://www.rbi.org.in/

## 2. Roles (Three-Person / Four-Eyes Separation)

| Role | Responsibility | Cannot do |
|---|---|---|
| **Maker** (1st line / Analyst) | Uploads filings, reviews extracted facts, enters corrections with reasons, runs calculations and policy checks, prepares draft outputs. | Cannot check or approve their own work (`ensure_distinct_actor`). |
| **Checker** (Independent reviewer / 2nd line) | Performs *effective challenge*: verifies page citations, checks conflict rationales, tests policy boundaries and quote status, signs off as Checker. | Cannot be the same person as the Maker; cannot bypass open readiness gates. |
| **Approver** (Credit / Policy Committee) | Reviews the signed-off pack, confirms bank-specific limits and policy pack approval, records final human sign-off. | Cannot be the Maker or Checker; cannot delegate approval to AI. |
| **AI Actor (`AI_ACTOR`)** | Reads text and drafts summaries only. | **Strictly read-only (`403 AI_ACTOR_FORBIDDEN`).** Never approves, resolves conflicts, sets verdicts, or fills recommendations. |

## 3. Small-Team Validation Checklist (SR 11-7 + RBI)

1. **Conceptual soundness:** Verify formulas use exact `Decimal` arithmetic (`NO float`) and match bank definitions; confirm policy rules cite an official clause (`clause_ref`) with a `LOCATED` quote.
2. **Independence ("No Self-Validation"):** Confirm Maker, Checker, and Approver are three distinct human user IDs; confirm the person who tuned a rule or entered a bank figure is not the sole validator.
3. **Effective challenge:** Spot-check at least 25% of mandatory facts against the PDF page image, verify all `conflict_retained` items retain both values, and confirm `"quote needs a person to check"` flags are resolved before reliance.
4. **Outcomes & boundary testing:** Run unit, boundary, and mutation suites (`T-FRM-*`, `T-POL-*`) after any formula or policy change; confirm division-by-zero, negative denominators, and mixed periods block rather than guess.
5. **Change management:** Changing any accepted fact marks downstream metrics `"needs re-review"` and logs a new version; never overwrite prior `accepted_values` or `audit_events`.

## 4. Evidence Kept

- Hash-chained `audit_events` (`GET /api/v1/deals/{id}/audit/verify` -> `"Record untouched"`)
- Immutable `accepted_values` lineage and `conflict_decisions` (both sides retained with mandatory reason >= 10 chars)
- Versioned `policy_packs` (`approved_by`, `approved_at`, `clause_ref`, `quote_status`)
- Draft/final output pack (`Excel working`, `Word/PDF note`, `Exception report`, `Audit pack`) with SHA-256 fingerprints

## 5. What the Tool Enforces vs What People Must Do

- **Tool enforces automatically:** `AI_ACTOR` write block (`403`), Maker != Checker != Approver (`ensure_distinct_actor`), mandatory reason length, `Decimal` arithmetic, write-once audit hash chain, readiness gate lock on final export, `"needs re-review"` stale propagation.
- **People must do:** Verify extracted facts against PDF pages, confirm bank-only figures (`bank.*`), verify `NOT_FOUND` / `AMBIGUOUS` policy quotes, approve the bank's policy pack, and make the investment decision.
