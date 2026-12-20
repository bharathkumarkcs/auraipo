# AURA-IPO

**From a 500-page offer document to a reviewed IPO appraisal note, with every number traced to its page.**

AURA-IPO is a decision-support desk for IPO appraisal. **AI reads. Code calculates and checks the policy. People approve.** It reads a DRHP / RHP, cites every figure to its page, computes ratios exactly with Python `Decimal`, tests the investment policy as code, and produces an Excel working, a Word / PDF note, an exception report and a hash-chained audit trail.

It never makes an investment decision. Every output is a **draft for review, not investment advice**.

- **Live demo:** https://auraipo-production.up.railway.app (open **Desk** at `/app/`). No sign-in is needed: every visitor gets a private workspace of their own.

## Start it with one command

You need **Python 3.12**. Node.js is not needed: the screens are already built in `web/out`.

| System | Command (run it in this folder) |
|---|---|
| Windows | `start.bat` (double-click it, or run it in a terminal) |
| macOS / Linux | `./start.sh` |
| Docker | `docker compose up -d --build` |

The first run creates `.venv`, installs the dependencies from `backend/requirements.lock` (a few minutes), prepares the database in `.local_data/`, and starts the app. Then open **http://127.0.0.1:8000/app/**.

Later runs start in seconds. To stop, press `Ctrl+C`.

Optional AI reader: copy `.env.example` to `.env`, set `OPENAI_API_KEY=...` and `LLM_MODE=hybrid`. Without a key the product runs fully in rules-only mode.

## Data to try it with

Use the folder **`aura-ipo-dataset`** that comes with this package; it sits next to this `aura-ipo` folder (public offer documents). If you only have the code, the download links are in [docs/USER_GUIDE.md](docs/USER_GUIDE.md#where-the-sample-files-come-from).

| Folder | What is in it |
|---|---|
| `aura-ipo-dataset/tonbo/` | Tonbo Imaging India Limited: RHP (554 pages), draft RHP, abridged prospectus, price band advertisement, exchange filings |
| `aura-ipo-dataset/more/` | One more company for a second deal: Chandrani Pearls (SME). Three more (Hunger Pangs, Pennar EBS, Muthoot Fincorp) are left out to keep the download under 50 MB; download links are in the user guide |

If you also have the full Tonbo case package (anchor letter, NSE issue information, post-anchor parameters, rating rationale, price band advertisements), add those PDFs to `aura-ipo-dataset/tonbo/` and upload them as well.

## How to use it, tab by tab

A full, story-style walk-through with every click is in **[docs/USER_GUIDE.md](docs/USER_GUIDE.md)**. In short:

| Tab | What you do there |
|---|---|
| **Deals** | Create a deal (name, issuer, Main board or SME). Open it to see its progress, key facts and the next step. |
| **Upload document** | Upload `aura-ipo-dataset/tonbo/Tonbo_RHP_2026-10_BSE.pdf` as *Red herring prospectus*, then press **Upload and read**. Reading the 554-page RHP takes about 20 seconds. |
| **Review facts** | Every fact with its value, page and the page text. Open a row and press **Use this value**, **Reject and correct** (with a reason) or **Not in document**. **Show page** opens the page with the number boxed. |
| **Facts that disagree** | When two readings or two files disagree, choose the right one and write a reason. The system never picks silently. |
| **Numbers and checks** | Work out the ratios and valuation (formula, inputs and source shown for each), enter the bank's own figures, and run the policy checks: pass, fail, conditional or manual review, each with its clause. |
| **Things to fix** | Missing facts, disagreements, stale market data, calculations that could not run, low-confidence readings and policy breaches, in one list. |
| **Download** | **Build all drafts**: the Excel working, the Word and PDF note, the exception report and the audit trail. The files use the facts you accepted, so accept facts first. |
| **Advanced** | Audit trail and versions, sample deal, licences. |

## Results (measured, with denominators)

Answer keys were built by two independent reviewers reading the page text. A reading counts as correct only if the value **and** the page match.

| Set | Documents | Keyed rows | Rules only: recall / precision | AI-assisted: recall / precision |
|---|---|---|---|---|
| Tonbo RHP (reference document) | 1 | 30 | **100.0%** (30/30) / 100.0% | **100.0%** (30/30) / 100.0% |
| Unseen set W7 (bank/NBFC, SME, main board) | 10 | 184 | 90.8% (167/184) / 99.4% | **94.0%** (173/184) / 99.4% |
| Unseen set W8 (main board, 9 sectors) | 9 | 164 | 84.1% (138/164) / 92.6% | 87.2% (143/164) / 92.9% |

| Other measures | Result |
|---|---|
| Exact calculation | Formula tests pass; all money uses `Decimal`; a lint gate blocks `float` in the money path. |
| Traceability | Every extracted value carries its file, page and the printed text; the note cites a file and page for each fact. |
| Policy checks | Each rule has boundary tests (one below, equal, one above). Unclear cases go to manual review for a person. |
| Speed | Machine time for the full 554-page Tonbo RHP: about 16 s (read 14.4 s, calculate and policy 0.25 s, outputs 0.8 s). |

## Architecture

| Layer | What |
|---|---|
| Reading | `pdfplumber` / `pypdfium2` word boxes, a table reader, period and unit detection, RapidOCR for scanned pages |
| Extraction | Deterministic label rules (`fields/*.yaml`, no company-specific rules), a second reader for cross-checks, an optional AI reader whose every value is checked against the page by code |
| Engines | `Decimal` calculation engine, policy-as-code engine (`policy/packs/`), conflict and exception registers |
| Workflow | FastAPI, SQLite or PostgreSQL, Alembic migrations, maker-checker approval, write-once SHA-256 hash-chained audit log |
| Outputs | `openpyxl` Excel with live formulas, `python-docx` note with every line labelled *Verified fact*, *System calculation*, *AI narrative* or *Reviewer judgement*, exception report, audit pack |
| Web | Next.js static export served by the same FastAPI process |

More: [docs/ARCHITECTURE_OVERVIEW.md](docs/ARCHITECTURE_OVERVIEW.md), [docs/TECHNICAL_NOTE.md](docs/TECHNICAL_NOTE.md), [docs/SECURITY_CONSIDERATIONS.md](docs/SECURITY_CONSIDERATIONS.md), [docs/PRODUCTIONISATION_ROADMAP.md](docs/PRODUCTIONISATION_ROADMAP.md), [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md). Third-party licences: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), [LICENCES.md](LICENCES.md).

## For developers

```bash
cd backend
../.venv/bin/python -m pytest -q          # Windows: ..\.venv\Scripts\python -m pytest -q
cd ../web && npm ci && npm test && npm run build
```

Health probes: `/healthz`, `/readyz`, `/metrics`.

---

Built for the AUreka Hackathon 2026. Draft for review, not investment advice.
