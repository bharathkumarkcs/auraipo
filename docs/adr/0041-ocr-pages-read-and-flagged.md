# ADR-0041: Scanned pages are read by OCR and every value from them is flagged for a person

- **Status:** Accepted
- **Source:** Playbook card P2.6; Spec Annex D.3, FR-RD-04/05; runtime settings `OCR_ENGINE`,
  `OCR_DPI`

## Context
The page router marks image-only pages as `OCR`. Until now the extraction pipeline only counted
them (`ocr_pages_pending`) and never read them, although RapidOCR (Apache-2.0) is a locked
dependency and the `OCR_ENGINE` and `OCR_DPI` settings existed. In the twelve sample files, five
pages are routed to OCR (one in a DRHP, four in an SME DRHP): an organisation chart, industry charts
and a peer table drawn as an image.

A run of RapidOCR on those pages found two things. It reads English text well (mean confidence
0.96 to 0.99). It also misreads numbers in ways a reader would not catch: the rupee sign came back
as `?`, and `9.3%` came back as `9.396`. It is slow on a laptop CPU: 13 to 90 seconds per page at
200 dpi.

## Decision
1. Reading has two passes (FR-RD-10: digital pages first, OCR pages after). The extraction job
   reads the text layer and **saves those fields first**, so they are usable at once; then it runs
   the OCR pass on the pages routed to OCR and saves what that finds. The engine factory is called
   only if at least one page is routed to OCR, so ordinary digital files never load the model.
2. Each OCR page is rendered at `OCR_DPI` and read through `ocr_page`. A page with no words or a
   mean confidence below the threshold stays `UNREADABLE`: nothing is taken from it.
3. Text from readable OCR pages goes through the same fact rules as the text layer; only facts
   found on those pages are kept. Every such candidate carries the flag `OCR_TEXT` and is stored
   with reader `OCR` (not `A`), and the screen labels it "Read from a scanned page (check it)".
   Such values are never accepted without a person, as for every candidate. If the text layer said
   "not disclosed" and OCR finds a value, the two rows disagree and a person decides.
4. `OCR_ENGINE=auto` or `rapidocr` uses RapidOCR when it is installed. `tesseract` has no binding in
   this build and `off` turns OCR off; both leave OCR pages counted as pending.
5. The job summary reports `ocr_pages_read`, `ocr_pages_unreadable` and `ocr_pages_pending`.
6. Financial tables are not read from OCR words in this change: statement pages in the samples
   all have a text layer, and OCR number errors in a table would be hard to spot.

## Hindi
The RapidOCR wheel ships Chinese and English recognition models only. Devanagari digits are already
converted (`convert_devanagari_digits`), and `RapidOcrEngine` accepts a `rec_model_path`, but no
Devanagari recognition model is in the kit. Adding one is a new third-party model file and needs the
human's approval first (D15). Until then a Hindi scan is read only as far as the English model
can, and its numbers go to review like any OCR value.

## Consequences
- An upload with scanned pages takes longer. Measured on the SME DRHP sample on a laptop CPU: the
  whole file took 392 seconds, of which the OCR pass on its four scanned pages took 333 seconds.
  The text-layer fields are saved before that, so the "first usable fields" time does not change.
  The job runs in the background, and `OCR_ENGINE=off` (admin console) turns OCR off.
- If the process stops during the OCR pass, the text-layer fields are kept, and a rerun of the
  job reports "already extracted": the OCR pages stay unread until the document is uploaded again.
- No change to the database schema: the reader column already holds a short text value.
