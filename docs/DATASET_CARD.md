# AURA-IPO dataset card

## Intended use and boundaries

The files in `samples/` and `datasets/` support document reading, exact-number calculation tests, and offline evaluation. They are not a source of investment advice. Every extracted number requires a page and cell citation, and a human reviewer must accept or decide values (`README.md`, `AGENTS.md`, Spec Sections 0–3 and 8).

## Inventory and verification status

| Material | Manifest / Location | Role | Verification status |
|---|---|---|---|
| Tonbo Imaging RHP & filings (`6` PDFs) | `samples/MANIFEST.json` | Primary development case (DD-19) | `0/6` downloaded in Git checkout (`NOT_DOWNLOADED`); fetch with `tools/fetch_samples.py` |
| HDB Financial Services DRHP (`1` PDF) | `samples/MANIFEST.json` | Mainboard hold-out (DD-18) | `NOT_DOWNLOADED` in Git; HDB RHP original remains listed in `MISSING.md` |
| Harit Industries DRHP (`1` PDF) | `samples/MANIFEST.json` | SME hold-out (DD-18) | `NOT_DOWNLOADED` in Git; keep separated from tuning |
| Encube Ethicals & Monomark Engineering (`4` PDFs) | `samples/MANIFEST.json` | Unseen stress documents | `NOT_DOWNLOADED` in Git |
| Processed HDB & Maharashtra Oil extracted JSON | `datasets/MANIFEST.json` (`datasets/offer_documents_processed/`) | Reader and retrieval dev | `61/61` dataset files verified by `tools/verify_kit.py` (with LF/CRLF git normalization) |
| FinQA & TAT-QA datasets + scorers | `datasets/MANIFEST.json` (`datasets/finqa/`, `datasets/tatqa/`) | Numeric and table arithmetic regression | Verified in `61/61` dataset check |
| Karnataka budget PDFs | `datasets/MANIFEST.json` (`datasets/stress_tests/karnataka_budget_pdfs/`) | Multi-page / bilingual stress | Verified in `61/61` dataset check; check publishing terms before external sharing |
| Tonbo RHP gold draft (`281` rows) | `eval/gold/tonbo_rhp_gold_draft.csv` | Draft benchmark label file | `DRAFT_UNVERIFIED`: requires human verification against the Tonbo RHP |

## Development and hold-out discipline

1. Keep HDB Financial Services and Harit Industries out of rule tuning, prompt exemplars, and threshold calibration (`DD-18`).
2. Freeze configuration, model IDs, and code before running hold-out evaluations; record input SHA-256 checksums (`Annex H`).
3. Confidential bank policy extracts and exposure records remain outside Git and must never enter public builds (`tools/confidential_guard.py`).
