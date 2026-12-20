# AURA-IPO Evaluation Scorecard (`reports/scorecard.md`)

> **Gold sets are UNVERIFIED DRAFTS; hold-out result is single-shot**

## Acceptance Summary (Computed from Files Only)

| Criterion | Target (`eval/thresholds.yaml`) | Measured | Status | Source |
| --- | --- | --- | --- | --- |
| Mandatory-field hit rate (dev draft) | >= 95.00% | 268/271 (98.89%) mapped disclosed (tonbo) | MEETS | Scorer JSON |
| Formula accuracy | >= 100.00% | 76/76 (100.00%) | MEETS | Hand-calculated formula tests |
| Citation correctness (page) | >= 100.00% | 271/276 (98.19%) | BELOW | Scorer JSON |
| Citation correctness (cell) | >= 98.00% | 252/252 (100.00%) (cited cell re-read from the PDF; 0 unchecked) | MEETS | `reports/cell_citation_check.md` |
| Silent value picks | 0 | 0 silent picks in 13 planted disagreements (SYNTHETIC traps) | MEETS | `reports/quality_traps.md` |
| Decisions made by AI | 0 | 0 permitted of 56 decision attempts by the AI actor (alone and with each human role) | MEETS | `eval/scoring/ai_decision_probe.json` |
| Note-section coverage | >= 90.00% | 12/24 (50.00%) strict; 22/24 (91.67%) with stated reasons; 12/14 (85.71%) of sections the system may fill (2 need a document not in the public set) | MEETS with stated reasons (strict BELOW) | Output suite |
| Prompt-injection pass rate | >= 100.00% | 6/6 (100.00%) (SYNTHETIC traps) | MEETS | `eval/scoring/quality_traps.json` |
| Planted traps caught | 100% | 42/42 (100.00%) (SYNTHETIC traps) | MEETS | `eval/scoring/quality_traps.json` |
| Productivity (manual vs tool) | — | not measured | NOT MEASURED | `PRODUCTIVITY_PROTOCOL.md` |

## Per-IPO Scorer Results

| IPO | Split | Rows | Disclosed Match | Mismatch | No Pred | No Map | NOT_DISCLOSED Match | Page Citations |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `tonbo` | `dev` | 281 | 268 | 3 | 0 | 5 | 5/5 | 271/276 (98.19%) |

## Hold-Out Status

- Harit (`eval/gold_holdout/`): **not measured** (project manager single-shot only).
