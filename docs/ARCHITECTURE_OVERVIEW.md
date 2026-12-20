# Architecture overview

AURA-IPO helps a bank's team appraise an IPO. It reads the offer document, cites every number to its page, calculates exactly, tests the bank's investment policy as code, and produces four outputs: an Excel working, a Word note, an exception report and an audit trail. **AI reads. Code calculates and checks rules. Humans approve.** The system never makes an investment decision.

## The parts

| Part | Folder | What it does |
|---|---|---|
| Web screens | `web/` | Static Next.js app served by the backend: deals, evidence map, conflict court, calculations, policy, exceptions, outputs, audit, health |
| API | `backend/app/api/` | FastAPI routes under `/api/v1`; every reply uses one envelope (`status`, `result`, `evidence`, `exceptions`, `meta`) |
| Login and roles | `backend/app/security/`, `backend/app/review/` | Local accounts, signed session tokens, eight roles, maker-checker rules, hash-chained audit events |
| Document vault | `backend/app/vault/` | Write-once storage of uploaded PDFs with a hash and a confidentiality label |
| Reading | `backend/app/reading/` | Page text and tables from the PDF text layer (`pdfplumber`, `pypdfium2`); pages without a text layer are routed to OCR |
| Extraction | `backend/app/extract/` | Field candidates, each with its document, page, unit, period and basis |
| AI router (optional) | `backend/app/llm/`, `backend/app/rag/` | Off by default (`LLM_MODE=off`); when on, a privacy gate decides which provider may see which label |
| Conflicts | `backend/app/conflicts/` | Finds disagreements between sources (value, unit, period, basis) and holds them open until a person resolves them |
| Calculations | `backend/app/calc/` | Formulas `FM-01` onwards in Python `Decimal`; a formula with a missing or non-comparable input is `BLOCKED`, never guessed |
| Policy | `backend/app/policy/`, `policy/packs/` | Policy rules as data; each verdict names the rule, clause reference, threshold and actual value |
| Readiness and workflow | `backend/app/readiness/`, `backend/app/workflow/` | Gates that must close before sign-off; versioned transitions, replay and diff |
| Outputs | `backend/app/outputs/` | The four outputs, rebuilt byte-for-byte from the same inputs |

## How data flows

```text
PDF upload ──> vault (hash, label, write-once)
           ──> reading (text layer or OCR route)
           ──> extraction (candidates with page citations)
           ──> evidence review  ◀── maker accepts, corrects or marks "Not available"
           ──> conflicts        ◀── a second person resolves each with a reason
           ──> calculations (Decimal formulas, BLOCKED on bad inputs)
           ──> policy check (rules as code, verdict per rule)
           ──> readiness gates
           ──> outputs: Excel working, Word note, exception report, audit trail
           ──> maker submits ─> checker signs ─> approver marks IC-ready
```

Every step writes an audit event into a hash chain. `verify` recomputes the chain; `replay` rebuilds what the deal looked like at any earlier moment.

## Where humans decide

| Decision | Who | What the system does instead |
|---|---|---|
| Which value of a field is right | Maker, then checker | Shows every candidate with its page; never picks one silently |
| How a source conflict is settled | A different user from the one who raised it, with a reason | Keeps the conflict open and the deal not ready |
| Whether a policy rule is met when judgement is needed | Reviewer | Marks the rule `MANUAL_REVIEW` |
| Whether the deal goes to the committee | Approver | Locks the outputs until all gates close |

The AI account can read but never approve, resolve, edit an accepted value or fill a recommendation.

## Connecting to the bank's own systems

Nothing here connects to a bank system today. The connection points are plain HTTP and files:

| Bank system | Interface (mock) | Direction |
|---|---|---|
| Single sign-on | The `Authenticator` interface in `backend/app/security/auth.py`; local passwords are the only implementation | Bank to AURA-IPO |
| Document management | `POST /api/v1/deals/{deal_id}/documents` (multipart PDF with a confidentiality label) | Bank to AURA-IPO |
| Credit or investment workflow | `GET /api/v1/deals/{deal_id}/versions` and the four output files from the outputs routes | AURA-IPO to bank |
| Audit archive | The audit trail export and `GET /api/v1/deals/{deal_id}/audit/verify` | AURA-IPO to bank |
| Approved model hosting | A provider entry in the AI router with `kind: local` and the labels it may see | AURA-IPO to model |

The full route list is in `web/tests/fixtures/openapi.json`, exported by `python tools/dump_openapi.py`.

## Where data lives

| Data | Place |
|---|---|
| Database | SQLite for one machine, PostgreSQL in Docker (`DATABASE_URL`) |
| Uploaded documents and outputs | `ARTIFACT_DIR`, write-once |
| Organiser and bank files | `bank_package/` (`BANK_PACKAGE_DIR`), ignored by Git |
| Real policy clause references | `policy/packs/local/` (`POLICY_PACK_DIR`), ignored by Git |
