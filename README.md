# AURA-IPO

**From a 500-page offer document to a reviewed IPO appraisal note, with every number traced to its page.**

AURA-IPO is a decision-support desk for IPO appraisal at a bank. **AI reads. Code calculates and checks the policy. People approve.** It reads a DRHP / RHP, cites every figure to its page, computes ratios exactly with Python `Decimal`, tests the investment policy as code, and produces an Excel working, a Word note, an exception report and a hash-chained audit trail.

It never makes an investment decision. Every output is a **draft for review, not investment advice**.

- **Live demo:** https://auraipo-production.up.railway.app (open **Desk** at `/app/` to sign in)
- **Sign in:** user `u-maker` (analyst), `u-checker` (head of desk), `u-dual` (maker and checker) or `u-admin`; password `aura-demo-2026`.
- Built for AUreka 2026, Use Case 2. A prototype, not a product of, or approved by, any bank.

## What it does

1. **Upload** an offer document (PDF). Text pages are read from the text layer; scanned pages go to OCR.
2. **Read and cite.** About 25 appraisal fields (issue size, fresh issue and offer-for-sale shares, revenue, profit after tax, EPS, net worth, cash flow from operations, contingent liabilities, borrowings, peer P/E and more) are extracted by deterministic rules. Each value carries its page, the printed text and a box on the page.
3. **AI as a second reader, never the decider.** An optional AI reader fills only what the rules missed. Code then checks every AI value against the page text; anything that cannot be found on the cited page is rejected.
4. **Conflicts are kept, not resolved.** When two readings disagree (for example group profit and the owners' share), both are kept and a reviewer chooses, with a written reason. Neither the AI nor the system decides.
5. **Calculate exactly.** Ratios and valuation metrics use `Decimal`, with the formula and inputs shown.
6. **Test the policy as code.** Each limit is a rule with boundary tests. Results are PASS, BREACH or MANUAL REVIEW, and a doubtful case is always MANUAL REVIEW.
7. **Review and sign off.** Maker-checker workflow, correction with a reason, regeneration, versions and diff. The audit log is write-once and SHA-256 hash-chained.
8. **Outputs.** An Excel working with live formulas, a Word note whose every line is labelled *Verified fact*, *System calculation* or *Reviewer judgement*, an exception report and an audit pack.

## Results (measured, with denominators)

**How we measured.** Answer keys were built by two independent AI reviewers reading the page text (not a bank person). A row counts only if both reviewers agree and the value is found next to its label on the cited page. A reading is correct only if the value **and** the page match. Unseen sets were locked (rules, AI prompt and key hashed) before scoring, and each was scored **once** per mode.

| Set | Documents | Keyed rows | Rules only: recall / precision | AI-assisted: recall / precision | AI cost per document |
|---|---|---|---|---|---|
| Tonbo RHP (development document, training) | 1 | 30 | **100.0%** (30/30) / 100.0% | **100.0%** (30/30) / 100.0% | 0.014 USD |
| **W7: fresh unseen** (bank/NBFC, SME, main board) | 10 | 184 | **90.8%** (167/184) / 99.4% | **94.0%** (173/184) / 99.4% | 0.008 USD |
| **W8: fresh unseen** (main board, 9 sectors) | 9 | 164 | **84.1%** (138/164) / 92.6% | **87.2%** (143/164) / 92.9% | 0.011 USD |
| W7 + W8 pooled (unseen) | 19 | 348 | **87.6%** (305/348) | **90.8%** (316/348) | about 0.01 USD |

95% Wilson intervals: W7 AI-assisted recall 89.6-96.6%; W8 AI-assisted recall 81.2-91.5%; pooled AI-assisted recall 87.3-93.4%.

**Where it stands against the 95% target:** met on the development document; not yet met on unseen documents (pooled 90.8% with AI help). Precision stays above 92% throughout, so when the tool shows a value it is usually right, and a wrong page counts as wrong. Most remaining misses are contingent liabilities printed only as items without a total, and net worth where a document prints both total equity and a differently defined net worth. Both cases are shown to the reviewer as missing or conflicting, never guessed.

Fixes made after W7 was scored were tested on W7 as development data (179/184) and then measured on the new, untouched W8 set. W8 is the honest unseen number.

| Other targets | Result |
|---|---|
| Exact calculation | Formula tests pass; all money uses `Decimal`; a lint gate blocks `float` in the money path. |
| Traceability | 9,196 of 9,196 found values (31 documents) have their excerpt on the cited page; 84% also carry a cell box. |
| Policy limits | Every limit in the public pack has boundary tests (one below, equal, one above). Unclear cases go to MANUAL REVIEW for a person. |
| Note sections filled | Tonbo: 20 of 24 sections, which is 100% of the sections a machine may fill (the other 4 are reviewer-only judgement sections). |
| Reviewer workflow | Scripted end-to-end walk-through on a fresh deal: 13 of 13 steps pass (upload, read, conflicts, calculate, policy, correct, approve, regenerate, audit). |
| Speed | Machine time for the full Tonbo RHP: 15.8 s (read 14.4 s, calculate and policy 0.25 s, outputs 0.8 s). |
| First-draft time saving | Not yet measured with a timed analyst. No public, measured benchmark for manual IPO-note drafting time was found, so no saving percentage is claimed. A timing sheet for a trial is in `docs/PRODUCTIVITY_TRIAL.md`. |

Full reports: `reports/accuracy_unseen_w7*.md`, `reports/accuracy_unseen_w8*.md`, `reports/accuracy_tonbo_*.md`, `reports/key_disputes_w7.md`, `reports/key_disputes_w8.md`, `reports/walkthrough.md`, `reports/note_fill_samples.md`. Decisions: `docs/adr/`.

## Architecture

| Layer | What |
|---|---|
| Reading | `pdfplumber` / `pypdfium2` word boxes, a table reader, period and unit detection, optional RapidOCR for scanned pages |
| Extraction | Deterministic label rules (`fields/*.yaml`, no company-specific rules), a second reader for cross-checks, an optional AI fallback reader verified by code |
| Engines | `Decimal` calculation engine, policy-as-code engine, conflict and exception registers |
| Workflow | FastAPI, SQLite or PostgreSQL, Alembic migrations, roles (MAKER, CHECKER, APPROVER, POLICY_OWNER, ADMIN, AUDITOR, read-only AI actor) |
| Outputs | `openpyxl` Excel with formulas, `python-docx` note, exception report, hash-chained audit pack |
| Web | Next.js static export served by the same FastAPI process |

AI providers are optional and configurable (OpenAI, Anthropic, Gemini or a local model through LiteLLM), with per-document and per-day cost caps. With no key the product runs fully in rules-only mode.

## Run it locally

```bash
python -m venv .venv
.venv/bin/pip install -r backend/requirements.lock        # Windows: .venv\Scripts\pip
.venv/bin/pip install -e backend --no-deps
(cd web && npm ci && npm run build)
(cd backend && ../.venv/bin/python -m alembic upgrade head)
AURA_DEMO_PASSWORD=choose-one .venv/bin/python run.py     # http://127.0.0.1:8000
```

Optional: set `OPENAI_API_KEY` (or another provider key) and `LLM_MODE=hybrid` to switch on the AI fallback reader. Docker: `docker compose up -d --build` (PostgreSQL + API + Nginx). Health probes: `/healthz`, `/readyz`, `/metrics`.

Public sample offer documents are listed with source URLs and SHA-256 in `samples/MANIFEST.json`; `python tools/fetch_samples.py` downloads them.

## Quality gates

`make test` (about 2,570 backend unit tests plus contract and security suites), `make lint` (ruff, black, mypy), `tools/no_float_lint.py`, `tools/licence_gate.py` (no GPL/AGPL/unknown licences), `tools/secret_scan.py`, web `npm test`, `lint`, `typecheck`.

## Limits

- Answer keys are AI reviews by two independent readers, not checked by a bank person.
- The bundled policy pack is a public, synthetic example; a bank must load and approve its own.
- Scanned-only documents were not part of the unseen sets.
- Legal pages (terms, privacy) are placeholders.
