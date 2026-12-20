# Leave-one-group-out folds (train + dev + DEV2, 25 documents)

Groups are fixed in `datasets/FOLDS.yaml` (G1 to G5, 5 or 6 documents each, mixing mainboard, SME and
bank/NBFC). In each round one group is held out: rules are changed using the other groups only, then the
held-out group is scored. Answer keys: AI review, not a bank person.

| Round | Held-out group | Before the round | After the round | Clean? |
|---|---|---|---|---|
| 1 | G1 (6 documents, 105 rows) | 98/105 = 93.3% | **101/105 = 96.2%** (95% interval 90.6 – 98.5) | **Partly.** The DEV2 errors of Airpro and Eco Fuel (both in G1) had been read in `accuracy_sealed_w5.md` before folds were set up |

Rounds 2 to 5 were not run as clean folds. During round 1, the errors of every other DEV2 document
were read in order to fix general causes, so G2 to G5 were already burnt for fold purposes. Their
later scores only show there was no regression (pool r5: train and dev 100%, DEV2 89.8%). They are not
generalisation evidence. The clean generalisation check is the fresh unseen set W6
(`reports/accuracy_unseen_rounds.md`): 78.5%.

Lesson: a held-out fold rose from 93.3% to 96.2% while the truly unseen W6 scored 78.5%. A fold whose
documents come from the same pool and filing period overstates how well the rules carry over.
