# Accuracy on DEV2 (the burnt wave-5 set), development data

DEV2 is the former wave-5 sealed set (ADR-0053). Its unseen first look is **64.0% (144/225)** and stays that
forever (`reports/accuracy_sealed_w5.md`). Everything below was measured **after its errors were read**, so it
is in-sample and is not an unseen number. Answer keys: AI review, not a bank person.

| Pool round | Change | DEV2 correct / 225 | Pool (train 5 + dev 10 + DEV2 10) correct / 505 | Pool precision |
|---|---|---|---|---|
| r0 | none (rules as at the sealed run) | 144 (64.0%) | 424 (84.0%) | 93.4% |
| r1 | pdfium word fallback when pdfminer sees no pages | | 448 (88.7%) | |
| r2 | scorer honours key units and `a | b`; wrapped labels; prose headers; SME cover rules | | 468 (92.7%) | 95.7% |
| r3 | single-column phrase headers | | 470 (93.1%) | 96.1% |
| r4 | single-column only as a fallback that reduces period problems | | 477 (94.5%) | 97.3% |
| r5 | contingent tables must sit under a contingent heading; entity wrap | **202 (89.8%)** | **482 (95.4%)** | **97.8%** |

At r5, train (5 documents, 99 rows) and dev (10 documents, 181 rows) are 100%, also in-sample. DEV2 95%
interval: 85.1 – 93.1. In the pool, 5 wrong values were shown in the asked slot at r5; 1 of them carried a
doubt flag.

Documents below 100% at r5: Aditya Creative Ornaments 15/23 (starred fiscal headers on the KPI page;
merged "Basic & Diluted" EPS), Bajaj Housing Finance 17/22 (EBITDA only in an accounting-ratio table;
offer size cited on the wrong page; single-line contingent table), Capital Small Finance Bank 22/23,
Pennar EBS 11/20 (older document layout).
