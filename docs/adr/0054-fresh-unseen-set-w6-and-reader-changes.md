# ADR-0054: Fresh unseen set W6, rule freeze by hash, and the reader changes made after DEV2

Status: accepted. Extends: ADR-0053.

## Context
ADR-0053 burnt the wave-5 sealed set, which became DEV2. Unseen numbers must now come from new
documents that no rule was tuned on. This ADR also records the design changes made while DEV2 was
used as development data, because they change behaviour the specification describes.

## Decision
1. **Fresh unseen set W6.** Ten public offer documents (three bank/NBFC/ARC, three SME on NSE Emerge,
   four mainboard) that appeared in no `datasets/*.yaml` file and not in `samples/MANIFEST.json`.
   They were downloaded with TLS verification on, and each URL and SHA-256 is recorded in the manifest
   (`added_for: wave6_unseen_*`) and in `datasets/UNSEEN_W6.yaml`.
2. **Keys before reading.** Answer keys were written from pypdfium2 text only
   (`eval/gold/specs_w6/` → `eval/gold/build_verified_w6.py` → `eval/gold/verified_unseen_w6/`),
   before the reader was run on any of these files. The keys are an AI review, not a bank
   person.
3. **Dual-basis rule in keys.** Where a document prints both standalone and consolidated statements for
   a period, or both the total and the owners' share of profit or equity, the key accepts either printed
   value (a `conflict` row). Where a contingent-liability summary has no printed total, the key is blank
   (printed-total rule, ADR-0052). Nil-only years are not keyed.
4. **Freeze by hash.** `eval/extract/rules_hash.py` hashes every `.py` file under `backend/app/reading`
   and `backend/app/extract`. `UNSEEN_W6.yaml` carries `status: locked` and that hash.
   `score_verified.py --split unseen_w6` refuses to run if the hash differs, and writes
   `reports/accuracy_unseen_w6.md` once. Later runs are refused (the reserve set uses the same rule).
5. **No scanned document in W6.** No recent public offer document without a text layer was found. A
   scanned file also cannot be keyed by the text-only builder without running OCR, which would break
   rule 2. The gap is stated in the report rather than filled with a weaker check.
6. **Reader changes made on DEV2 (development data, not unseen):**
   - pdfium word fallback when pdfminer reports fewer pages than the file has
     (`backend/app/reading/pdfium_words.py`; pypdfium2 is already on the approved stack);
   - deterministic second reader on the page text for key terms, with disagreements filed as
     `SECOND_READER` exceptions (`backend/app/reading/second_reader.py`). It never changes a value;
   - header and label rules: prose lines above a table are not headers; a wrapped label that ends on a
     connector joins the next line; a single-column phrase-header fallback is used only when it reduces
     period problems;
   - cover rules for SME table layouts and bracketed CIN; contingent tables must sit under a
     contingent-liabilities heading;
   - scorer: honours the key's unit column for cover amounts (lakh/crore to million), accepts `a | b`
     alternatives, reports how many wrong shown values carry a doubt flag, and has a `--diag` output;
   - note drafting: extractive, verbatim sentences with page numbers, labelled "AI-draft" and checked by
     the quote verifier. A section with no source shows "Not available". Year columns align to the
     document's latest full year (`backend/app/outputs/note_extractive.py`).

## Consequences
The W6 result is the only clean unseen number produced after DEV2 was burnt. Once its errors are read,
W6 becomes development data and the next fresh set needs new documents. The pooled unseen figure
combines the W5 first look (144/225) with W6 and the reserve first look, each scored once.
