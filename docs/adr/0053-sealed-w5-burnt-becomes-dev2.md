# ADR-0053: The wave-5 sealed set is burnt and becomes DEV2; generalisation is checked by folds

Status: accepted. Deviates from: the earlier plan to keep one sealed set until the end (ADR-0048).

## Context
The wave-5 sealed set (10 public documents, keys in `eval/gold/verified_holdout_w5/`, AI review, not a
bank person) was scored once after a rule freeze: 144 of 225 keyed rows, **64.0% recall**, 82.8%
precision (`reports/accuracy_sealed_w5.md`). To improve the reader its errors must now be read, which
ends its use as an unseen set.

## Decision
1. The set is declared burnt. `datasets/SEALED_W5.yaml` is renamed `datasets/DEV2.yaml` (top key
   `dev2`). The answer-key CSV files are not moved or edited; the scorer points `--split dev2` at the
   same folder. `reports/accuracy_sealed_w5.md` is kept unchanged as the set's unseen first-look
   result: **64.0% stays its unseen number forever**, whatever DEV2 scores later.
2. Generalisation without a new sealed set is checked by leave-one-group-out folds over train, dev and
   DEV2 (`eval/extract/folds.py`). Each round one group is held out and scored once; a group whose
   errors were read is burnt for that round and the next round holds out another group. Held-out
   recall is reported per round in `reports/accuracy_folds.md`. Fold numbers are not unseen numbers.
3. The only unseen numbers are first-look scores of fresh sets locked before the reader is run on them
   (`reports/accuracy_unseen_rounds.md`), plus the reserve set scored once (`reports/accuracy_reserve.md`).
4. The scorer gains `--split dev2|pool|reserve`, `--docs` (fold filter), `--diag` (row-level JSON
   lines for cause review) and a count of wrong values that carry a doubt flag.

## Consequences
DEV2 numbers after this ADR are in-sample. Reports must name which set each number comes from.
