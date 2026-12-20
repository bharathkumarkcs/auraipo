# ADR 0048: more real offer documents and a three-way split (train, dev, sealed hold-out)

Status: accepted.
Context: accuracy had been measured on four documents the rules were written with, which says nothing about unseen filings. Only 5 files in the kit had a verified key.
Decision:
- 23 new public offer documents were downloaded from the original publishers only (SEBI, NSE Emerge, one lead manager's site) and listed in `samples/MANIFEST.json` with source URL and SHA-256. They cover main board and SME, manufacturing, services, renewables, one NBFC and one exchange; RHP and DRHP; one document with about 40 scanned pages and a second partly scanned.
- `datasets/DEV.yaml` splits them by company: 10 DEV (rules may be fixed from their errors), 9 sealed hold-out (no error looked at while writing rules; scored once at the end), 4 reserve (not keyed). TRAIN stays the existing four.
- Answer keys are built by `eval/gold/build_verified_w4.py` from `eval/gold/specs_w4/*.txt`. Each answer is read off the printed page and the script refuses an answer it cannot find next to its label on a page. A key row is marked `two-pass` when the value prints on two or more pages (summary and full statement), else `one-pass`. The reviewer is an AI ("AI review, not a bank person"). Blank and not-in-type fields are listed in `blanks/`.
- Keys cover only the fields printed clearly (name, issue type, lead managers, registrar, revenue, EBITDA, PAT, net worth, diluted EPS, operating cash flow, contingent liabilities). The denominator is the keyed rows, not 25 fields x documents.
- Two key corrections were made on DEV after seeing the reader's output (the lists of lead managers were incomplete); hold-out keys were not changed after anything was run.
- The SEBI host's certificate chain is not in the curl store on the build machine, so those PDFs were fetched with certificate checking off for public files only; the SHA-256 is recorded. Tools keep verification on.
Consequences: DEV numbers are in-sample for the rules fixed against them. Only the hold-out number is an unseen-document number, and only once.
