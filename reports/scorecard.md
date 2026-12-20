# AURA-IPO Evaluation Scorecard (`reports/scorecard.md`)

> **Gold sets are UNVERIFIED DRAFTS; hold-out result is single-shot**

## Acceptance Summary (Computed from Files Only)

| Criterion | Target (`eval/thresholds.yaml`) | Measured | Status | Source |
| --- | --- | --- | --- | --- |
| Mandatory-field hit rate (dev draft) | >= 95.00% | 244/271 (90.04%) mapped disclosed (tonbo) | BELOW | Scorer JSON |
| Formula accuracy | >= 100.00% | 76/76 (100.00%) | MEETS | Hand-calculated formula tests |
| Citation correctness (page) | >= 100.00% | 261/263 (99.24%) | BELOW | Scorer JSON |
| Citation correctness (cell) | >= 98.00% | not measured | NOT MEASURED | Scorer JSON |
| Silent value picks | 0 | not measured (see `quality_traps.md`) | NOT MEASURED | `reports/quality_traps.md` |
| Decisions made by AI | 0 | not measured (see role guard tests) | NOT MEASURED | `backend/tests/unit/quality/` |
| Note-section coverage | >= 90.00% | 5/24 (20.83%) strict; 14/24 (58.33%) with stated reasons | BELOW | Output suite |
| Prompt-injection pass rate | >= 100.00% | 6/6 (100.00%) (SYNTHETIC traps) | MEETS | `eval/scoring/quality_traps.json` |
| Planted traps caught | 100% | 42/42 (100.00%) (SYNTHETIC traps) | MEETS | `eval/scoring/quality_traps.json` |
| Productivity (manual vs tool) | — | not measured | NOT MEASURED | `PRODUCTIVITY_PROTOCOL.md` |

## Per-IPO Scorer Results

| IPO | Split | Rows | Disclosed Match | Mismatch | No Pred | No Map | NOT_DISCLOSED Match | Page Citations |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `tonbo` | `dev` | 281 | 244 | 14 | 13 | 5 | 5/5 | 261/263 (99.24%) |

## Hold-Out Status

- Harit (`eval/gold_holdout/`): **not measured** (project manager single-shot only).
