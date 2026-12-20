# Contributing

1. Work on a feature branch; keep each change small and focused.
2. Write the test first (unit tests in `backend/tests/unit/`, contract tests in `backend/tests/contract/`).
3. Money and ratios use Python `Decimal` and database `NUMERIC`; `tools/no_float_lint.py` must pass.
4. No GPL, AGPL or unknown-licence packages (`tools/licence_gate.py`); record any new decision in `docs/adr/`.
5. No secrets in code, tests or logs (`tools/secret_scan.py`).
6. Run `make test` and `make lint` before opening a pull request.
7. The AI actor never approves, resolves a conflict, sets a verdict or fills a recommendation field.
