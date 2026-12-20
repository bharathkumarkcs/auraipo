# Technical note

Decision support for IPO appraisal at a bank. AI reads, code calculates and checks rules, humans approve. The system never makes an investment decision and never writes a recommendation.

## Architecture
FastAPI backend (SQLAlchemy, SQLite for the demo; the schema is portable), a static web front end, an outbox job queue for reading. Parts, data flow and the human decision points are in `docs/ARCHITECTURE_OVERVIEW.md`. Short version:
1. **Read:** PDF text by pypdfium2, tables by rule readers, OCR (RapidOCR) only for scanned pages; every candidate keeps its page, quote and reader. Companion documents (exchange page, anchor letter, rating note, advertisement) have their own layout readers.
2. **Check:** footing and offer-term checks, a cross-document source hierarchy (a disagreement becomes an exception with both values and pages), unit and period guards.
3. **Calculate:** a registry of 76 formulas on Python `Decimal`; the Excel working holds the same formulas and is cross-checked against the code result.
4. **Policy:** rules as data (YAML packs). A bank pack read from the bank's own extract has status `BANK_EXTRACT`: each rule quotes its source words, readings that disagree are all tested and shown, and a person at the bank confirms the words before any conclusion.
5. **Outputs:** Excel working, Word and PDF note, exception report, audit trail. Every figure in prose passes a numeric guard that ties it to a sourced block; advice wording is refused.

## Dependencies
Listed in `backend/pyproject.toml` and `docs/SBOM.json`. Banned: PyMuPDF, MinerU, docxtpl, Marker, Surya, Nougat and any GPL, AGPL or unknown-licence package (`tools/licence_gate.py`). LightGBM and scikit-learn are present for the optional rankers; no model is trained on the bank's data.

## Security controls
Role checks on every route (maker, checker, auditor, AI account that can never approve); write-once candidates, accepted values and compliance results; a hash-chained audit log that can be verified; prompt-injection scanning of document text; the AI account cannot resolve a conflict or set a verdict; confidential bank files are git-ignored and a guard (`tools/confidential_guard.py`) fails the build if they leak; the policy words and figures are read at run time (`POLICY_PACK_DIR`, `BANK_PACKAGE_DIR`). Details: `docs/SECURITY_CONSIDERATIONS.md`.

## How to run
`python run.py` from the repository root after `pip install -r backend/requirements.lock`, `pip install -e backend --no-deps` and `npm run build` in `web/` (see `docs/RUNBOOK.md`). Tests: `make test` (backend suite), `make lint`, `make eval-smoke`. Demo: `docs/DEMO_SCRIPT.md` and `docs/DEMO_RUNBOOK.md`. Local only; nothing is sent to an outside service unless an administrator enables it for public text.
