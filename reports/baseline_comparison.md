# AURA reader against a naive baseline, same documents, same answer keys

Naive baseline (`eval/extract/naive_baseline.py`): for each financial key, take the first line in the
document that starts with a plain label, parse its numbers with `float()`, and map them to the key's own
periods in order. Being handed the periods is generous help the real reader never gets. Text keys take the
first regex match of a plain cue. Scoring rule for both: correct = value equal **and** page among the key's
pages. Answer keys: AI review, not a bank person.

| Set | Documents | Keyed rows | Naive baseline correct | AURA reader correct | Status of the AURA number |
|---|---|---|---|---|---|
| W6 fresh unseen (scored once) | 10 | 247 | 90 (36.4%) | **194 (78.5%)** | unseen |
| Reserve (scored once) | 4 | 87 | 27 (31.0%) | **63 (72.4%)** | unseen |
| Pool: train 5 + dev 10 + DEV2 10 | 25 | 505 | 276 (54.7%) | **482 (95.4%)** | in-sample (rules were tuned on these) |

On the unseen sets the rules roughly double the naive result (36.4% to 78.5%, and 31.0% to 72.4%).
The pool gap (54.7% to 95.4%) is larger because the rules were tuned on those documents. Use the unseen
rows when comparing. The baseline also has no unit, scale, period or basis checks, and no doubt flags, so
none of its wrong values would be flagged for a reviewer.
