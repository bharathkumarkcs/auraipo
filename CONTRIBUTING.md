# Contributing to AURA-IPO

Read `AGENTS.md` and `docs/specification/AURA_IPO_Build_Playbook.md` before making changes.

## Rules
1. Work on one Playbook phase at a time on a feature branch (`feat/<phase>-<short>`). Never push directly to `main`.
2. Write tests first using Annex H test IDs.
3. Use `Decimal` for all money, ratios, and quantities. Never use `float` in `calc/`, `policy/`, `outputs/`, or `extract/`.
4. Use only permissive dependencies listed in Spec Section 6.2. Never add PyMuPDF, MinerU, docxtpl, or AGPL/GPL/unknown-licence packages.
5. Never commit secrets, model weights, or large PDFs.
6. Update `docs/build_status/PROGRESS.md` and `docs/build_status/NOTES.md` after every task card.
