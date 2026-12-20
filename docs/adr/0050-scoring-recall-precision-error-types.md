# ADR 0050: how accuracy is scored

Status: accepted.
Decision: `eval/extract/score_verified.py` gives each keyed row one outcome: CORRECT (value, period and page match), WRONG_PAGE, WRONG_SCALE_SIGN (value times a power of ten, or its negative), WRONG_VALUE, WRONG_PERIOD (right value under another period) or MISSING.
Recall = correct of all rows. Precision = correct of the rows where a value was shown. Values shown on a field the document leaves blank or never holds are counted separately (`Shown on blank`).
Limits: precision counts keyed rows only; an extra value the reader shows for a period nobody keyed is not counted. Every report states the set (TRAIN, DEV or sealed hold-out), the denominator and that the reviewer is an AI.
