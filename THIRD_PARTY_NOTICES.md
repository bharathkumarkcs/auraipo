# Third-party notices

AURA-IPO is our own code. It installs open-source packages from PyPI and npm; each keeps its own licence. The full
list of Python packages and their licences is in `LICENCES.md` (generated from `backend/requirements.lock`), and
`tools/licence_gate.py` blocks any GPL, AGPL or unknown-licence package.

## Public documents

Offer documents used for testing are public filings obtained from SEBI, NSE and BSE websites. They are not stored
in this repository; `samples/MANIFEST.json` lists each source URL and SHA-256, and `tools/fetch_samples.py`
downloads them for software testing only.

## OCR packages (installed from PyPI, not vendored)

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

## Bundled font

| Material | Location in repo | Licence file |
| --- | --- | --- |
| Inter (variable font, SIL Open Font License 1.1) | `web/public/fonts/inter-var.woff2` | `web/public/fonts/inter-LICENSE.txt` |
