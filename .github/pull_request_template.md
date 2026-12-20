## Summary
<!-- What changed and why, in three to six lines -->

## Tasks covered
<!-- List task ids from handover/<name>/TASKS.md or WAVE2_TASKS.md -->

## Checks
- accept command output: ACCEPTED / NOT ACCEPTED
- Tests added:
- Measured results:

## Not done / follow-up
<!-- Anything left, and anything handed to another part -->

## Checklist
- [ ] `python tools/confidential_guard.py` prints CLEAN
- [ ] No secrets in code, tests, logs, or commits
- [ ] No `float` or `round()` in `calc/`, `policy/`, `outputs/`, or `extract/`
- [ ] No banned packages (`PyMuPDF`, `MinerU`, `docxtpl`, AGPL/GPL/unknown)
- [ ] Money and ratios use `Decimal` / `NUMERIC`
- [ ] `web/tests/fixtures/openapi.json` and `docs/TRACEABILITY.md` regenerated if needed
