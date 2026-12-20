# ADR-0042: Document-type awareness in the mandatory bank fields

Status: accepted

## Context
A DRHP has no price band, lot size, bid dates or anchor allocation; an RHP has no anchor allocation. These fields were reported as plain "not found", which counts as a miss and raises a critical warning, although the document cannot hold them.

## Decision
- `fields/bank_field_map.yaml` gets `not_in_document_types` per bank field (price band, lot size, open and close dates, implied market cap inputs: DRHP; anchor fields: DRHP and RHP). The source is the SEBI process order, not any one issuer.
- Coverage reports four states: FOUND, MISSING, NOT_IN_DOCUMENT_TYPE, BLANK_IN_DOCUMENT (label printed with [●]).
- The mandatory warning list skips a field only when every document of the deal is of a type that never holds it. FOUND always wins. No value is ever filled.
- A cover-page reader (`facts_cover.py`) and a merge rule (`merge_second_source`) add a second source per key; a blank first source yields to a found second source, otherwise both are kept as candidates.
- Scoring (WS1) will treat NOT_IN_DOCUMENT_TYPE as correct abstention only when the verified gold also says absent.

## Consequences
Honest coverage numbers; fewer false critical warnings on a DRHP. Deviation from Spec A19 (flat list of mandatory fields).
