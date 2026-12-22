# ADR 0001: Page-layout sizes in PDF renderers

Date: 2026-12-22. Status: accepted.

## Context

The no-float lint (`tools/no_float_lint.py`) forbids float literals and the `float` name in
`app/calc`, `app/policy`, `app/outputs` and `app/extract`, so no money value is held as a float.
The PDF renderers for the IC note and the exception report sit in `app/outputs` and need page
sizes in centimetres and font sizes in points, which the PDF library takes as floats. They hold
no money: every figure they print arrives as already-formatted text from Decimal code.

## Decision

A renderer may opt in with the line `# no-float-lint: layout-only`. In such a file float
literals and the `float` name are allowed. Calls to `float()` and `round()` stay forbidden, so a
Decimal can never be converted to a float there. Two files use it today:
`app/outputs/ic_note_render.py` and `app/outputs/exception_report.py`.

## Consequences

The money rule is unchanged for every other file. Tests in `tests/unit/test_p0_gates.py` prove
that the marker allows layout sizes and still blocks conversions.
