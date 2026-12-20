# Tonbo RHP Real Bench Score (`eval/scoring/tonbo_real_scores.md`)

> **CAVEAT:** `eval/gold/tonbo_rhp_gold_draft.csv` is an **unverified draft** (`DRAFT_UNVERIFIED` on every row). These numbers are measured against that unverified draft and are **not** a verified accuracy figure. Rules in P2/P3 were also written with sight of the Tonbo text.

## Inputs (Read-Only)
- `extract.json` SHA-256: `b26eddb6291f711fc76c04ef3aa6b3458aaa1af2dbef03e3b8e54f7cc9064ea2` (reported: `176/176`)
- `extract_facts.json` SHA-256: `4a7d2ebd259d86e0f1098f1cc262aa49f51fb63af3ecdb453eea17a71fbf688a` (reported: `77/105`)
- `gold_key_map.yaml` SHA-256: `4a81f459a40b28a387acd3b48ab0eb622c163195ec66ef4eaf3a590b7728c2ba`
- Total draft gold rows scored: **281**

## Disclosed Rows — Value Totals

| Outcome | Count |
| --- | ---: |
| `MATCH` | 117 |
| `MISMATCH` | 2 |
| `NO_PREDICTION` | 12 |
| `NO_MAPPING` | 145 |
| **Subtotal (Disclosed)** | **276** |

## `NOT_DISCLOSED` Rows — Scored Separately

| Outcome | Count |
| --- | ---: |
| `NOT_DISCLOSED_MATCH` | 5 |
| `NOT_DISCLOSED_MISMATCH` | 0 |
| `NOT_DISCLOSED_NO_PREDICTION` | 0 |
| `NO_MAPPING` | 0 |
| **Subtotal (`NOT_DISCLOSED`)** | **5** |

## Per-Dimension Breakdown (All Rows)

| Dimension | Counts |
| --- | --- |
| `value` | `MATCH`: 117, `MISMATCH`: 2, `NOT_DISCLOSED_MATCH`: 5, `NO_MAPPING`: 145, `NO_PREDICTION`: 12 |
| `unit` | `NO_MAPPING`: 145, `NO_PREDICTION`: 136 |
| `period` | `NO_MAPPING`: 145, `NO_PREDICTION`: 136 |
| `basis` | `NO_MAPPING`: 145, `NO_PREDICTION`: 136 |
| `page` | `MATCH`: 19, `MISMATCH`: 13, `NO_MAPPING`: 145, `NO_PREDICTION`: 104 |

## Citation Correctness

- Page correctness (mapped predicted pages): **19/32** (59.38%)
- Cell correctness: **0/0** (not measured)

## Per-Field-Group Accuracy (Disclosed Mapped Rows)

| Field Group | Total | Mapped | Disclosed Match | Mismatch | No Pred | Accuracy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `bs` | 84 | 32 | 32 | 0 | 0 | 100.00% |
| `capital` | 3 | 1 | 1 | 0 | 0 | 100.00% |
| `cf` | 16 | 12 | 12 | 0 | 0 | 100.00% |
| `fin` | 76 | 48 | 48 | 0 | 0 | 100.00% |
| `holding` | 18 | 0 | 0 | 0 | 0 | not measured |
| `issue` | 22 | 14 | 9 | 0 | 1 | 90.00% |
| `issuer` | 14 | 9 | 7 | 2 | 0 | 77.78% |
| `legal` | 5 | 0 | 0 | 0 | 0 | not measured |
| `lockin` | 3 | 0 | 0 | 0 | 0 | not measured |
| `objects` | 2 | 0 | 0 | 0 | 0 | not measured |
| `offer` | 21 | 13 | 8 | 0 | 5 | 61.54% |
| `peer` | 3 | 0 | 0 | 0 | 0 | not measured |
| `secondary` | 1 | 0 | 0 | 0 | 0 | not measured |
| `valuation` | 13 | 7 | 0 | 0 | 6 | 0.00% |

## Page Mismatches (13 Rows)

| Row ID | Gold Page | Predicted Page | Gold Quote Also on Predicted Page | Note |
| --- | ---: | ---: | --- | --- |
| `TON-191` | 0 | 1 | no | Gold quote not found on predicted page |
| `TON-196` | 88 | 7 | yes | Quote also present on predicted page |
| `TON-201` | 1 | 2 | yes | Quote also present on predicted page |
| `TON-202` | 1 | 2 | yes | Quote also present on predicted page |
| `TON-203` | 1 | 2 | yes | Quote also present on predicted page |
| `TON-215` | 462 | 0 | no | Exact gold quote not verbatim on predicted page; value/table appears in different wording |
| `TON-216` | 462 | 0 | no | Exact gold quote not verbatim on predicted page; value/table appears in different wording |
| `TON-217` | 462 | 0 | no | Exact gold quote not verbatim on predicted page; value/table appears in different wording |
| `TON-218` | 462 | 0 | no | Exact gold quote not verbatim on predicted page; value/table appears in different wording |
| `TON-221` | 462 | 0 | no | Exact gold quote not verbatim on predicted page; value/table appears in different wording |
| `TON-222` | 462 | 0 | no | Exact gold quote not verbatim on predicted page; value/table appears in different wording |
| `TON-223` | 462 | 0 | no | Exact gold quote not verbatim on predicted page; value/table appears in different wording |
| `TON-224` | 462 | 0 | no | Exact gold quote not verbatim on predicted page; value/table appears in different wording |

## Notes on Missing Per-Row Dimensions
- `extract.json` reports aggregate `by_field` (`4/4` exact Decimal) and `by_period` ISO dates, and does not emit per-row `unit`, `period`, `basis`, or `pdf_page_index0` strings; those dimensions are scored `NO_PREDICTION` for mapped rows rather than tuned or guessed.
- `extract_facts.json` reports `page_agrees_with_gold` as `[got_page, gold_page]` and omits `unit`, `period`, and `basis`; those omitted dimensions are scored `NO_PREDICTION`.
- Rows whose gold key (or base key before `[...]`) has no `dictionary_key` in `gold_key_map.yaml` are scored `NO_MAPPING` across all dimensions.
