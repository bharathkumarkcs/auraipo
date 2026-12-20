# Third-party notices

This repository includes and adapts material from the sources below. Each keeps its own licence. Where a licence file exists it is included in `LICENSES/` or next to the material.

## Adapted under MIT (licence texts in `LICENSES/`)

| Material | Source repository | Location in repo | Licence file |
| --- | --- | --- | --- |
| footnote | `prutxvi/footnote` | `reference_code/footnote/` | `LICENSES/LICENSE_footnote.txt` |
| credit-memo-workbench | `ahmedshahrukhali/credit-memo-workbench` | `reference_code/credit-memo-workbench/` | `LICENSES/LICENSE_credit-memo-workbench.txt` |
| agentic-financial-planner-lab | `jman4162/agentic-financial-planner-lab` | `reference_code/agentic-financial-planner-lab/` | `LICENSES/LICENSE_agentic-financial-planner-lab.txt` |
| ai-due-diligence-analyst | `Tanzil-Ali-Rizvi/ai-due-diligence-analyst` | `reference_code/ai-due-diligence-analyst/` | `LICENSES/LICENSE_ai-due-diligence-analyst.txt` |
| ai-ipo-research-analyst (code, and processed offer-document data) | `SunitSinghDhaliwal/ai-ipo-research-analyst` | `reference_code/ai-ipo-research-analyst/`, `datasets/offer_documents_processed/`, `datasets/offer_documents_eval_sets/` | `LICENSES/LICENSE_ai-ipo-research-analyst.txt` |
| LLM_table2db (code; the budget PDFs are separate) | `xKDR/LLM_table2db` | `reference_code/LLM_table2db/` | `LICENSES/LICENSE_LLM_table2db.txt` |
| FinQA (dev and test splits, scoring code) | `czyssrs/FinQA` | `datasets/finqa/` | `LICENSES/LICENSE_FinQA.txt` |
| TAT-QA (dev and test_gold splits, scoring code; data licence CC BY 4.0 per its README) | `NExTplusplus/TAT-QA` | `datasets/tatqa/` | `LICENSES/LICENSE_TAT-QA.txt` |

The reviewed code was read, not run, and has not been security-tested. Adapted MIT code will be recorded here with repository, commit, file, and line range.

## Public documents

Offer documents, announcements and abridged prospectuses in `samples/` and the Karnataka budget volumes in `datasets/stress_tests/` are public documents obtained from SEBI, NSE, BSE, lead manager and government websites. The source URL and retrieval date of each is in `samples/MANIFEST.json`. Check the terms of use of each host before sharing outside the team. They are included for software testing only.

## Not bundled (licence reasons)

Thirteen reviewed repositories have no licence file, FinLongDocQA is non-commercial and financebench states no licence. They are listed with their pinned commits in `tools/reference_repos.json` and are fetched into `.reference/` (gitignored) for reading only, never redistributed.

## Installed Python packages added by `feat/p2-reader` (not vendored; installed into the branch venv only)

| Package | Version | Licence (from package metadata) | Used for |
| --- | --- | --- | --- |
| rapidocr-onnxruntime | 1.4.4 | Apache-2.0 | OCR hook, `backend/app/reading/ocr.py` (optional, imported lazily) |
| onnxruntime | 1.32.0 | MIT | runs the OCR models |
| opencv-python | 5.1.0.95 | Apache-2.0 (the wheel also bundles FFmpeg libraries, LGPL; dynamic, not modified) | image handling for RapidOCR |
| pyclipper | 1.4.0 | MIT | RapidOCR text-box post-processing |
| Shapely | 2.2.0 | BSD-3-Clause | RapidOCR text-box post-processing |

RapidOCR ships its text detection and recognition models inside the wheel (PP-OCR family exported to ONNX).
Their licence is stated by the RapidOCR project as Apache-2.0; this was NOT independently verified from a
model card here. The Devanagari (Hindi) recognition model is NOT installed and was not fetched: status UNSURE.
Hindi digit conversion (U+0966 to U+096F to ASCII) is plain code and is tested.

### Docling (Reader B, `feat/p2-reader`; installed into the branch venv only, approved)

| Package or weights | Version | Licence |
| --- | --- | --- |
| docling, docling-core, docling-ibm-models, docling-parse, docling-slim | 2.158.0 / 2.110.0 / 4.0.5 / 7.29.1 / 2.158.0 | MIT (package metadata) |
| torch, torchvision, transformers, huggingface-hub, pandas, scipy, rapidocr, opencv-python-headless | 2.15.0, 0.29.2, 5.27.1, 2.7.0, 3.1.2, 1.18.1, 3.10.1, 5.1.0.95 | Apache-2.0 / BSD (package metadata) |
| weights `docling-project/docling-layout-heron` | downloaded from the Hugging Face hub | apache-2.0 (model card front matter) |
| weights `docling-project/docling-models` (TableFormer) | downloaded from the Hugging Face hub | cdla-permissive-2.0 (model card front matter) |

Weights are not committed. CDLA-Permissive-2.0 is a permissive data/model licence with notice obligations; the
project's licence gate checks packages only, so the weight licences above were read from the model cards by hand.

## Bundled font

| Material | Location in repo | Licence file |
| --- | --- | --- |
| Inter (variable font, SIL Open Font License 1.1) | `web/public/fonts/inter-var.woff2` | `web/public/fonts/inter-LICENSE.txt` |
