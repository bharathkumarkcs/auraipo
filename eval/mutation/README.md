# Policy mutation suite

`backend/tests/unit/policy/test_mutation_matrix.py` records T-POL-11..100. The
expected verdicts are hand written for boundary values, every Annex C operator,
missing and stale inputs, wrong board, draft packs, what-would-flip, and limits.
All data is SYNTHETIC. Run from `backend/`:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/unit/policy -q
```
