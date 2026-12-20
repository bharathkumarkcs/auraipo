# Model cards

Every model the system can run, what it is used for, what was measured, and its limits. Numbers
here are measured on public sample documents on a laptop CPU; none is an accuracy claim for other
documents. No model makes a decision: each one only reads or suggests, and a person accepts.

| Model | Used for | Installed by default | Licence |
|---|---|---|---|
| RapidOCR (PP-OCRv4 detection, recognition; mobile v2.0 direction) | Reading pages with no text layer | Yes (inside the `rapidocr-onnxruntime` wheel) | Apache-2.0, as stated by the RapidOCR project; not checked against a model card here |
| Docling layout (heron) and TableFormer | Optional second table reader for cross-checks | No | Apache-2.0 (heron), CDLA-Permissive-2.0 (TableFormer), read from the model cards |
| multilingual-e5-small | Optional text embedder for section search | No (the default is a hashing embedder, no model) | Not recorded; confirm before installing |
| A language model chosen by the bank (Reader B) | Suggesting a value on a page the rule reader found nothing on | No (`LLM_MODE=off` by default) | Depends on the model chosen |
| Trained models (label mapper, unit detector and others, Playbook P9) | Not built | No | none |

## RapidOCR

- **Files:** `ch_PP-OCRv4_det_infer.onnx`, `ch_PP-OCRv4_rec_infer.onnx`, `ch_ppocr_mobile_v2.0_cls_infer.onnx`, run by onnxruntime.
- **Where:** `backend/app/reading/ocr.py`, called by the OCR pass after the text layer is saved (ADR-0041). Setting `OCR_ENGINE` (`auto`, `rapidocr`, `off`) and `OCR_DPI` (default 200).
- **Languages:** Chinese and English recognition only. No Devanagari (Hindi) model is installed; Hindi digits printed as Devanagari are converted to ASCII by plain code.
- **Measured:**
  - The four scanned pages of the Harit DRHP (an organisation chart, industry charts and a peer table drawn as an image): mean word confidence 0.96 to 0.99; 13 to 90 seconds per page at 200 dpi; 333 seconds in all.
  - A cropped image of the Tonbo price-band advert (dense newspaper layout): word recall about 0.43 against the text layer at 150 dpi (`backend/tests/unit/reading/test_ocr_real.py`).
- **Errors seen:** the rupee sign read as `?`; `9.3%` read as `9.396`; words run together without spaces.
- **Guards:** a page with no words, or a mean confidence below the threshold (`fields/ocr_thresholds.yaml`), stays unreadable and gives nothing. Lines below the line threshold are flagged. Every value from an OCR page is stored with reader `OCR` and shown as "Read from a scanned page (check it)". Tables are not read from OCR.

## Docling layout and TableFormer

- **Where:** `backend/app/reading/cross_check.py`, only when Docling is installed. It is not in `requirements.lock`; the weights are not committed.
- **Use:** a second, independent reading of a table, compared with the rule reader. A disagreement is shown to a person; neither reading wins by itself.
- **Measured:** not measured in this build.

## Embedder for section search

- **Default:** `HashingEmbedder`, a deterministic hashing of words (no model, no download). Section search recall at 6: 0.9677 on field cases inside the expected sections, 0.9459 on all pages (target 0.95; `reports/bench/retrieval_reranked.json`). The re-ranker (`backend/app/rag/rerank.py`) is fixed rules, not a model.
- **Optional:** `E5Embedder` (multilingual-e5-small through sentence-transformers), imported only if installed. Not measured in this build.

## Language model (Reader B)

- **Where:** `backend/app/rag/reader_b.py` through `backend/app/llm/`. Off unless `LLM_MODE` is set. Local models run through Ollama on the same machine; cloud providers only where the router allows the document's data label.
- **No fixed model:** the bank chooses it. In this build Reader B was run only in `stub` mode; no real model result is claimed (REMAINING_WORK B1).
- **Guards:** a suggestion survives only if its quote is on the cited page and the value is inside the quote; instruction-like or hidden text is never shown to the model; suggestions are stored as `PROPOSED` and never accepted by the system; a kill switch (`AI_KILL_SWITCH`) turns all AI calls off.

## Trained models

The Playbook's trained models (P9: label mapper, unit detector, table stitcher, page router, anchor classifier, calibrators) are not built (REMAINING_WORK C6). No trained model is registered or active. When one is added, its card goes here with: data hash, features, metrics on held-out IPOs, the gate it passed, limits and versions.

## qwen2.5:1.5b as a blind second reader (tried, not adopted)

- **Licence:** Apache-2.0 (read from the model's own bundle with `ollama show --license`).
- **Where:** a local Ollama daemon, through `app/llm/router.py` and `app/rag/reader_b.py`; the
  evaluation harness is `eval/extract/second_reader_dev.py`. Mode stays `off` by default.
- **Measured:** nothing. The DEV run did not complete (long pages, a small default context and the
  machine ran out of memory). No recall or precision is claimed for this model.
- **Decision:** not adopted (ADR-0051). Accuracy numbers in `reports/` come from the rule reader only.
