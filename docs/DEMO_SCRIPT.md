# AURA-IPO Hackathon Demo Script (6 Minutes, Synthetic Data)

All live screens in this walkthrough use **SYNTHETIC** data (`draft for review, not investment advice`).
**Core rule:** AI reads. Code calculates and checks rules. Humans approve. The system never makes an investment decision.

---

## Minute-by-minute walkthrough

### 0:00 – 0:45 | Problem & guardrails (`/deals/`, `/sample-deal/`)
- **Click:** Open **Sample deal** (`/sample-deal/`) or **Deals** (`/deals/`).
- **Say:** "AURA-IPO is a decision-support desk for IPO appraisal. Every number is traced to its source page, every ratio is computed deterministically in Python `Decimal` (no floats), and the AI account is strictly read-only—it never approves or gives investment advice."

### 0:45 – 2:00 | Review facts, printed vs stored, and dependents (`/evidence-map/`)
- **Click:** Open **Review facts** (`/evidence-map/`), toggle **Show SYNTHETIC example**, expand a financial fact (e.g., *Revenue from operations*), and click **Show on page** to open the virtualised 554-page viewer.
- **Say:** "Each fact shows the value as printed with its unit beside the exact stored value, plus its page and quote. When a reviewer corrects a value with a mandatory reason, downstream metrics immediately show **Needs re-review** and only those dependent formulas recompute."

### 2:00 – 3:00 | Conflicts & policy checks (`/conflict-court/`, `/calculations/`)
- **Click:** Open **Facts that disagree** (`/conflict-court/`), then **Numbers and checks** (`/calculations/`) -> **Bank checks** (with **Show SYNTHETIC example**).
- **Say:** "When two pages disagree, AURA-IPO keeps both values—never silently picking one. On **Bank checks**, each rule cites the official SEBI, SCRR, or RBI clause and flags **`quote needs a person to check`** whenever a quote is not located or ambiguous."

### 3:00 – 4:15 | Draft outputs & four note labels (`/outputs/`)
- **Click:** Open **Download** (`/outputs/`), point to the six readiness gates and the **Note preview (field labels)** table.
- **Say:** "Final downloads stay locked until all readiness gates close. Every line in the note carries one of four labels—**Fact**, **Calculated**, **Reviewer**, or **AI-draft**—and recommendation fields stay blank: **To be filled by the reviewer**. Every output carries **draft for review, not investment advice**."

### 4:15 – 5:00 | Audit chain & maker-checker sign-off (`/audit/`)
- **Click:** Open **History and audit** (`/audit/`) with **Show SYNTHETIC example**.
- **Say:** "Every edit, calculation, and sign-off is written to a tamper-evident SHA-256 hash chain (**Record untouched**). Maker and checker must be different people; the AI account cannot sign off."

### 5:00 – 6:00 | Honest Scorecard & What we did NOT do
- **Show** the seven targets from `README.md` and `reports/`:

| # | Target | Honest measured number (with denominator) | Status |
|---|---|---|---|
| 1 | Extraction >= 95% on unseen filings | Sealed W4 hold-out (unseen): **163 / 179 rows** across 9 docs (**91.1% recall**, **97.6% precision**). Train 99/99, DEV 179/181 (in-sample). Answer keys are AI-reviewed, not a bank person. New `SEALED_W5` (10 docs, 225 keys) is locked and awaiting scoring. | Not met yet (91.1% < 95%) |
| 2 | Exact calculation 100% | Formula tests pass (`T-FRM-01..120`, 76/76 in brief suite); Excel/Python parity not fully cross-checked. | Partly measured |
| 3 | Traceability 100% | **8,234 / 8,234** found values (31 docs) have their excerpt on the cited page; **7,063 / 8,234 (85.8%)** carry a cell box. | Measured |
| 4 | Policy limits tested, breaches/doubts flagged | Rules run on public pack; **15 LOCATED, 7 AMBIGUOUS, 5 NOT_FOUND** quotes; bank has not approved the pack. | Partly measured |
| 5 | >= 90% of note sections filled | **22 / 24 (91.7%)** on one live deal earlier; not re-run across all templates. | Partly measured |
| 6 | >= 60% less first-draft time | **No timed manual run exists** (`docs/run_sheets/timed_manual_run.md` ready; no saving claimed). | Not measured |
| 7 | Reviewer can correct, approve, regenerate, see history | UI & 70+ web tests pass; **no real bank reviewer session** completed yet (`docs/run_sheets/usability_session.md` ready). | Partly measured |

### What we did NOT do (honest slide)
- We did **not** tune rules on the sealed hold-out sets (`91.1%` stays reported honestly below `95%`).
- We did **not** invent bank policy limits, legal prose, or productivity timings.
- We did **not** let AI approve a deal, resolve a conflict, or fill a recommendation field.
- Real-person verification of answer keys, bank policy pack approval, and the timed/usability sessions remain open for bank reviewers.
