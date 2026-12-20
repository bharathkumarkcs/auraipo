# Productionisation roadmap

AURA-IPO today runs on one machine (Python and SQLite) or in Docker Compose (with PostgreSQL). It has been built and tested with public offer documents and synthetic policy values. This page lists what a real deployment inside a bank would need. **The hosting choice stays open** (rule D24). Nothing below assumes a particular cloud, data centre or vendor.

## What a real deployment needs

| Area | Today | Needed for production | Owner (suggested) |
|---|---|---|---|
| Sign-in | Local accounts with hashed passwords and signed sessions | Single sign-on through the bank's identity provider, plugged into the `Authenticator` interface; joiner and leaver handling; role mapping from the bank's directory groups | Bank IT security |
| Hosting | One machine or Docker Compose | An approved environment chosen by the bank (open, D24); separate development, test and production; network rules that allow only the bank's users | Bank infrastructure |
| Database | SQLite or a PostgreSQL container | Managed PostgreSQL with encryption at rest, point-in-time recovery and restricted administrator access | Bank database team |
| Backups | The manual PostgreSQL steps in `docs/RUNBOOK.md` | Scheduled backups of the database and the artifact folder; a restore test on a fixed cycle; retention that matches the bank's record-keeping rules | Bank operations |
| Monitoring | `/healthz`, `/readyz`, `/metrics`, `/alerts` and `ops/check_health.py` run by hand | Metrics and alerts wired into the bank's monitoring tool; on-call contacts; error-rate, queue, disk, audit-chain and AI-quota alerts from `ops/ALERT_RULES.md` | Bank operations |
| AI models | Off by default; optional providers through the router | Only models the bank has approved, hosted where the bank allows; `CONFIDENTIAL` material only to providers of kind `local`; recorded model ids and prompt versions; a spend cap | Bank model risk and IT |
| Policy versioning | Policy packs as YAML; committed packs are synthetic; real clauses only in a private overlay | Policy packs owned by the policy owner, changed only through review, each version approved (`approved_by`) and kept; an output always names the pack version it used | Policy owner |
| Audit | Hash-chained events, verify and replay | Export of the audit trail to the bank's archive; read access for internal audit; retention rules | Internal audit |
| Secrets | Environment variables and the encrypted secret store | The bank's secret vault, key rotation on a fixed cycle, no shared keys between environments | Bank IT security |
| Data protection | Confidentiality labels, hidden documents, confidential guard | A data classification review of the labels against the bank's own classes; a privacy review of what personal data offer documents contain | Bank data protection |
| Testing | Unit, contract, module, security and HTTP end-to-end tests; nightly evaluation | The same suites in the bank's pipeline, plus a penetration test and a load test on the chosen hosting | Bank IT and project team |
| Answer sets | Draft, unverified | Expected values checked by a DCM analyst for each scored document, then a fresh single-shot hold-out score | DCM team |

## People and process

| Item | What is needed |
|---|---|
| Reviewer training | A short course on the review screens: reading citations, resolving conflicts with a reason, overriding a value, and what `MANUAL_REVIEW` and `BLOCKED` mean |
| Runbook ownership | A named owner for `docs/RUNBOOK.md` and the alert rules |
| Change control | Releases through the bank's change process; the release check (`tools/public_release_check.py`) and the acceptance checks (`tools/accept.py`) as entry criteria |
| Model governance | A record per AI provider: purpose, data it may see, evaluation results, approval |
| Productivity evidence | Timed manual-against-tool runs following `docs/build_status/PRODUCTIVITY_PROTOCOL.md`; no timing is claimed until they are run |

## Suggested order

1. Verify the answer sets and re-measure (`docs/KNOWN_LIMITATIONS.md`), so that every later decision rests on checked numbers.
2. Choose the hosting (D24) and set up separate environments, the database and backups.
3. Connect single sign-on and the secret vault.
4. Approve the policy packs and move the real clauses into the governed overlay.
5. Approve the AI providers, or keep AI off.
6. Wire monitoring, train reviewers, run a pilot on live deals alongside the manual process, and compare.
