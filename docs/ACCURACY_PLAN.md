# AURA-IPO accuracy plan: from "works on Tonbo" to "works on any real offer document"

Status: IN PROGRESS. Steps marked DONE in section 8 and section 14 are built; the rest is plan.
Owner: whoever continues the build. Resume prompt: section 12.

This plan **reworks** the existing system. It does not rebuild it. The reading pipeline, Decimal maths, policy pack, outputs, audit and web app stay as they are.

---

## 1. The honest position today

| What | Measured value | What it really means |
| --- | --- | --- |
| Tonbo RHP, financial statement values | 176/176 against the draft gold | Statement tables are read well. |
| Tonbo RHP, text facts | 92/105 against the draft gold | 13 misses: 6 are a subject name the gold spells differently (CEAQ India, Vinimaya, "Total A+B+C+D"), 2 have no rule, 5 are gold wording ("NIL (Offer for Sale only)" vs our "0", upper case names). |
| Tonbo mandatory fields (scorecard) | 244/271 = 90.04% | Target is 95%. The scorecard file is older than the last fixes; re-run before quoting. |
| HDB DRHP, financial statements | 185/185 against the draft gold | Statement reading **generalises** to a new company and a new sector (NBFC). |
| Text facts on unseen documents | Tonbo 73 fact keys; HDB 33; Encube 33; Harit 17 | Text-fact rules **do not generalise**. They were written while looking at Tonbo. |
| Mandatory bank fields found per document | see section 1.1 | The number the judges will feel on an unseen document. |
| Harit hold-out | not measured | No one has scored it. |
| Local AI reader (Ollama) | not measured | The router exists; no model was ever run. |
| Gold files | DRAFT_UNVERIFIED, 2 documents | One person, unchecked. Any accuracy we quote is "against a draft". |

### 1.1 Mandatory bank fields found per document (text layer only, no OCR)

Filled from `coverage.py` (section 11). A "found" field is not a correct field; this counts coverage only.

Columns: Encube DRHP, HDB DRHP, Harit DRHP (SME), Tonbo DRHP, Tonbo RHP. Y = a FOUND value under that field's key.

| Bank field | Sev. | Enc | HDB | Har | T-D | T-R |
| --- | --- | --- | --- | --- | --- | --- |
| issuer name | CRIT | - | - | - | Y | Y |
| industry | CRIT | - | - | - | - | - |
| issue type | CRIT | Y | Y | - | Y | Y |
| fresh issue amount | CRIT | - | - | - | Y | Y |
| offer for sale amount | CRIT | - | - | - | - | - |
| offer for sale shares | CRIT | - | - | - | Y | Y |
| total issue size | CRIT | Y | - | - | - | - |
| price band | CRIT | - | - | Y | - | - |
| lot size | CRIT | - | - | - | - | - |
| open and close dates | CRIT | - | - | - | - | Y |
| listing exchange | CRIT | Y | Y | - | Y | Y |
| lead managers | CRIT | Y | Y | - | Y | Y |
| registrar | NON | - | Y | - | Y | Y |
| objects of issue | CRIT | - | - | - | - | - |
| pre and post issue shares | CRIT | Y | Y | - | Y | Y |
| revenue | CRIT | Y | Y | Y | Y | Y |
| EBITDA | NON | - | - | - | - | - |
| PAT | CRIT | - | Y | Y | Y | Y |
| net worth | CRIT | - | - | - | Y | Y |
| total debt | NON | - | - | Y | Y | Y |
| operating cash flow | CRIT | - | - | Y | Y | Y |
| diluted EPS | CRIT | - | Y | - | Y | Y |
| contingent liabilities | NON | - | - | - | - | - |
| implied market cap inputs | CRIT | - | - | Y | Y | Y |
| anchor investor fields | CRIT | - | - | - | - | - |
| **Total** | | **6/25** | **8/25** | **6/25** | **15/25** | **16/25** |

How to read this:
- Even on Tonbo RHP the **app pipeline** fills 16/25, while the Tonbo scorer reports 36/38 mandatory rows. Part of the gap is **key names**: the pipeline emits keys (for example the price band, lot size and objects keys) that `fields/bank_field_map.yaml` and `fields/gold_key_map.yaml` do not join up. Fixing that join is cheap and is step 1 of WS1.
- Some blanks are correct: a DRHP has no price band, lot size, bid dates or anchor fields.
- The rest are real misses on unseen documents: issuer name, fresh/OFS, net worth, EPS, objects, registrar. Statement values (revenue, PAT, cash flow) are mostly there, which matches the 185/185 HDB result.

### 1.2 Why the score drops on a new document

1. **Text-fact rules are worded for Tonbo.** Example: the registrar, the promoters and the legal name are found on Tonbo and missed on Harit, although every SEBI offer document states them. The rules look for Tonbo's sentence shapes.
2. **The document type changes which fields exist.** A DRHP has no price band, no bid dates and no lot size. Today these show as "not found". They must show as "not in this document type" so they are neither a miss nor a guess.
3. **We test on one company.** Rules written with sight of Tonbo score well on Tonbo. That number says nothing about the judges' document.
4. **No confidence that means anything.** Confidence values are fixed numbers, not learnt from data. We cannot say "we are 98% sure of the fields we fill".
5. **Only one reader for text facts.** Financial tables have footing checks. Text facts have no second opinion.

---

## 2. What the judges will measure (Spec 2.4 and UJ-12)

- Mandatory-field accuracy **≥ 95% per IPO, on Tonbo and on each unseen IPO**.
- 100% of material facts cite the right page.
- 0 silent value picks; 0 AI decisions.
- Note-section coverage ≥ 90%.
- UJ-12: a new RHP (main board or SME, digital or scanned) loads with **no code change**.

The likely live test is: "Here is an RHP you have never seen. Show us." Everything below is ranked by how much it helps that moment.

The winning message is not "we got 100%". It is: **"Every value we fill is right and cited; anything we are not sure of is sent to a person with the page open; we measured this on N real offer documents we never tuned on."** That is what a bank credit committee wants, and it is honest.

---

## 3. What the research says (short)

Sources in section 13.

1. **Big AI models alone do not reach bank accuracy.** FinanceBench: GPT-4-Turbo with retrieval was wrong or refused on 81% of questions; with the right page given it reached about 85%. Finding the right page is the hard part.
2. **Checks by code are the biggest lever.** Accounting identities and cross-section agreement catch wrong picks and turn them into "re-pick" or "send to review". Neuro-symbolic papers require every number an AI returns to appear verbatim on the cited page.
3. **Table models do not transfer without in-domain data.** Table Transformer exact match on a new dataset was 42–69% depending on training data, and 65–81% after cleaning labels. Our pdfplumber + rules reader already gets 176/176 and 185/185 on statements; keep it, and use a second engine only as a disagreement signal.
4. **Label mapping to a fixed list is a small classification problem.** Papers on XBRL tagging get weighted F1 around 0.82–0.90 with BERT for 10,000+ tags. We have about 270 fields, so a light model (character n-gram TF-IDF + logistic regression, or LightGBM) with a dictionary first and abstention below a threshold is enough.
5. **Abstention (selective prediction) is how systems reach 98–99% precision.** Fill only what passes checks and a learnt confidence threshold; route the rest to a person. Spec D.8 already describes this (T_high 0.9, T_low 0.6).
6. **No public labelled dataset of Indian offer documents exists.** The Hugging Face sets found are OCR text with no field labels (one has no licence; one is non-commercial). We must build our own real gold set.

---

## 4. Where real training and test data comes from (no synthetic data)

Every value below is copied from a real public document and verified by a person against the page. Nothing is made up.

| Source | What it gives | How to use | Limits |
| --- | --- | --- | --- |
| SEBI "Public Issues" filings (DRHP, RHP, final prospectus) | The documents themselves | Download **by hand**, record URL and SHA-256 in `samples/MANIFEST.json`; never commit PDFs | SEBI website policy: reproduce with acknowledgement; ask permission before redistributing |
| The same document, several sections | Price band, issue size, fresh/OFS split, lot size, dates appear on the cover, in "The Offer", in "Summary of the Offer Document" and in "Basis for Offer Price" | **Cross-section agreement** = an automatic provisional label | Only a pre-fill; a person confirms |
| DRHP vs RHP vs abridged prospectus of the same company | The same restated figures 2–3 times | Agreement = provisional label; disagreement = a real change or a reading error, both worth checking | RHP may add a newer stub period |
| NSE basis-of-allotment PDF (after listing) | Final issue price, shares allotted, listing date | Manual download only | NSE terms forbid automated scraping |
| First shareholding-pattern XBRL after listing (NSE/BSE) | Post-issue promoter %, total post-issue shares | Manual download, low volume, internal evaluation only | Same terms |
| First annual results XBRL after listing | Last restated year revenue, PAT, EPS as the comparative column | Match on the overlapping year | Reclassification can move a figure; flag a gap above 1%, do not fail it |
| PDF bookmarks / table of contents of each offer document | Page ranges for the SEBI-fixed chapters | Free labels for the **page router / section tagger** | Some documents have no bookmarks |
| Reviewer corrections in the app (P9.5) | Every accept/edit is a labelled row | Feeds retraining | Starts after go-live |

**Do not use:** Chittorgarh or Moneycontrol data (written permission needed), the Hugging Face IPO text sets (no licence or non-commercial), Marker/Surya (non-commercial weights), Nougat (CC-BY-NC), PyMuPDF, MinerU, anything GPL/AGPL.

### 4.1 The real gold set to build

- **40 offer documents**: 30 main board, 10 SME; mix of sectors including 3 banks/NBFCs; mix of units (₹ million, ₹ lakh, ₹ crore); at least 8 RHPs with a matching DRHP; 3 with scanned pages.
- **Split by company, never by page:** 25 train, 5 validation, 10 **hold-out**. Hold-out hashes go in `datasets/HOLDOUT.yaml`; the CI check refuses them in any training file (Playbook P9.1, T-ML-01…05).
- **Fields:** the 25 bank mandatory fields (`fields/bank_field_map.yaml`) first, then the rest of Annex A.
- **Labelling flow:** the tool pre-fills from cross-section agreement and external sources; person 1 confirms each value against the page; person 2 checks the hold-out set independently. Store value as printed, unit as printed, normalised Decimal in ₹, page, source, and agreement status.
- **Units:** 1 crore = 100 lakh = 10 million. Normalise to ₹ Decimal from the unit the document states. Per-share values (EPS, NAV, price) are never scaled. Ratios stay as printed.
- **Cost:** about 40–60 minutes of a person per document for the 25 mandatory fields once pre-fill works. This is the one human step the plan cannot skip.

Until people label, the tool may build **provisional** labels by agreement. Provisional labels may train a model; only person-verified labels may **score** one.

---

## 5. The target design: locate → read → check → decide-to-fill-or-abstain

```
PDF ─► page router (DIGITAL / OCR)        [exists; train on bookmarks]
    ─► section tagger (SEBI chapters)      [NEW model; labels from bookmarks + TOC]
    ─► candidate generators per field      [rework the rules: many candidates, not one]
         • tables: existing statement reader + label mapper (dictionary, then ML)
         • text: anchor phrase + value pattern, run inside the right chapter only
    ─► checks (code)                       [extend: identities + cross-section agreement]
    ─► ranker + calibrated confidence      [NEW model; LightGBM on candidate features]
    ─► fill if confidence ≥ threshold, else "Needs review" with the page open
```

Nothing here lets the AI decide. Models only rank candidates that a rule produced from the page; code checks them; a person approves.

---

## 6. Work streams, in order of impact on an unseen document

Each stream has a test first, a measurable exit and an owner folder. No calendar dates (D19).

### WS1. Real gold set and an honest scorer (needed by everything else)
0. Join the keys: make every key the pipeline emits for a bank field resolve through `fields/bank_field_map.yaml` (section 1.1 shows Tonbo RHP at 16/25 in the pipeline vs 36/38 in the scorer). Add `eval/extract/coverage_by_doc.py` (section 11) with a test. Then re-measure section 1.1.
1. `tools/gold/prefill.py`: for a PDF, write a CSV of provisional values for the 25 mandatory fields with page and source, from (a) our extractor, (b) cross-section agreement, (c) a manually saved external file (allotment PDF, XBRL) if present. Marked `PROVISIONAL`.
2. A small review sheet (CSV or a page in the web app) where a person sets each row to `VERIFIED` or corrects it. Never edit `eval/gold/*.csv` drafts; new verified gold goes in `eval/gold_real/<doc>.csv`.
3. Scorer per document and per field, with these rules recorded in an ADR before use (not to inflate scores):
   - text compare ignores case and spacing; names compare after normalising apostrophes;
   - "not in this document type" (for example price band in a DRHP) is scored as **correct abstention**, not a miss, only when the gold also says absent;
   - a wrong filled value counts double against a blank (we prefer review over a wrong value).
4. Report: precision on filled fields, coverage (share filled), and per-document accuracy, on train, validation and hold-out separately.
- **Exit:** 10 real documents verified (hold-out first), scorer report in `reports/real_gold.md`.

### WS2. Section tagger (find the right pages on any document)
SEBI ICDR fixes the chapter order and titles (Cover, Definitions, Risk Factors, Summary of the Offer Document, The Offer, Capital Structure, Objects of the Offer, Basis for Offer Price, Industry Overview, Our Business, Restated Financial Information, Outstanding Litigation, Offer Structure, …).
1. Labels: from each PDF's bookmarks and printed table of contents (page ranges) on 40+ real documents. This needs no human time.
2. Model: per page, TF-IDF of the first 40 lines + heading words + position in document → LightGBM (both packages already installed). Smoothing so chapters are contiguous.
3. Every text-fact rule then runs **only inside its chapter**. This alone removes most wrong picks from prose elsewhere.
- **Exit:** chapter accuracy ≥ 0.97 of pages on hold-out documents; recall of the eight chapters the mandatory fields need ≥ 0.99.

### WS3. Text facts that generalise (the biggest accuracy gain)
1. Turn each text rule into a **candidate generator**: keep all matches in the right chapter, not the first.
2. Features per candidate: chapter, distance to anchor phrase, how many sections repeat the same value, value type check, page position, table vs prose, agreement with linked fields.
3. Ranker: LightGBM (lambdarank or binary) trained on WS1 train documents; confidence from isotonic calibration on validation documents (P9.3, ECE ≤ 0.08).
4. Rewrite the missed basics first, by cause not by company (D7): legal name (cover page, largest bold line ending in "Limited"), registrar / BRLMs (cover page "REGISTRAR TO THE OFFER", "BOOK RUNNING LEAD MANAGERS" blocks), promoters ("Our Promoters are" in Capital Structure / Our Promoters), fresh issue and OFS (The Offer table), pre/post shares (The Offer table), objects (Objects of the Offer table total).
5. Document-type awareness: if DRHP, mark price band, lot size, bid dates as `NOT_IN_DOCUMENT_TYPE` (a reason, not a value).
- **Exit:** on hold-out documents, mandatory text facts precision ≥ 0.98 on filled fields and coverage ≥ 0.85.

### WS4. Checks by code (turn wrong values into review items)
Add to the existing footing checks:
- fresh issue + OFS = total issue size (amount and shares, where printed);
- pre-issue shares + fresh shares = post-issue shares;
- price band identical on cover, The Offer and Basis for Offer Price;
- P/E ≈ price / EPS (tolerance = half the last printed digit); NAV ≈ net worth / shares; RoNW ≈ PAT / net worth;
- PAT and net worth in the Summary of the Offer Document = the restated statements for the same period;
- EBITDA = PBT + finance cost + D&A − other income (only when the document states its own EBITDA definition; otherwise report "definition not stated");
- objects of the issue items sum to the stated total.
On failure: try the next-ranked candidate; if none passes, abstain with the failing check as the reason.
- **Exit:** every check has a unit test with a real-document example (page cited) and a planted-error test.

### WS5. Label mapper model for statement rows (Spec D.8, gate 12.5)
1. Training rows: every statement row label on 25 train documents, labelled by the dictionary where exact, and by a person for the rest. Add synonyms from the Ind AS XBRL taxonomy element labels.
2. Model: character 3–5-gram TF-IDF + logistic regression (scikit-learn). Dictionary match first; model only for rows the dictionary misses.
3. Accept a model mapping only if the statement still foots after the mapping.
- **Exit (gate 12.5):** top-1 ≥ 0.95 on answered rows, abstain ≤ 15%, wrong-answer ≤ 2%, on hold-out documents.

### WS6. Scanned pages
OCR already runs after the text layer and flags values (ADR-0041). Measure OCR field accuracy on the 3 scanned documents in the gold set. Any OCR value stays "check it". Hindi needs the model the human must download (REMAINING_WORK A9).

### WS7. Optional second readers (ask the human first: new package or model, D15)
- **Docling / TableFormer (MIT)** as Reader B for statement and peer tables, on located pages only (2–6 s per table on CPU). Disagreement with Reader A → review. Check the model weights' licence before use.
- **Local small LLM (Qwen2.5 or Phi via Ollama, Apache/MIT)** as Reader B for prose fields (objects, industry, litigation counts). Rules: answer must quote the page; every number must appear verbatim on the cited page; never fills a field on its own; off by default in air-gapped mode. Measure on WS1 hold-out before switching on.
- Ask the judges (the questions email already does) whether paid cloud models are allowed. If yes, they follow the same rules and are measured the same way.

### WS8. Re-measure and show it
- Re-run `make nightly` and the scorecard after each stream; the Scorecard page shows per-document measured values and "not measured" where true.
- Add a "Real documents" table to `reports/scorecard.md`: document, type, board, fields filled, precision, needs-review count, seconds.

---

## 7. ML rules that keep this honest

- Split by company. A document in hold-out never appears in training, rules or tuning.
- Report train, validation and hold-out separately. Quote only hold-out numbers in public.
- Freeze rules before scoring the hold-out. If a rule changes after seeing hold-out errors, that document moves to train and a new one joins hold-out.
- Model scores are floats inside the model only; they become `Decimal` confidence at the boundary. No float touches a money value.
- Every model has a card in `docs/MODEL_CARDS.md`, a data hash, a gate (Spec 12.5), and stays inactive if the gate fails; the rule path stands in.
- Never edit gold to make a test pass. Never invent a value: unknown is "Not available".

---

## 8. Order of work and expected effect

| Step | Stream | Needs a person? | Expected effect on unseen documents |
| --- | --- | --- | --- |
| 0 | WS1.0 key join + coverage_by_doc.py **DONE** | No | Removes false blanks; honest coverage table |
| 1 | WS1 scorer + prefill + 10 verified docs | Yes (labelling) | We finally know the real number |
| 2 | WS3.4 + WS3.5 rewrite basics by cause, document-type awareness **DONE** | No | Largest single jump in mandatory coverage |
| 3 | WS2 section tagger | No (bookmark labels) | Fewer wrong picks from prose |
| 4 | WS4 checks | No | Wrong values become review items: precision up |
| 5 | WS3.1–3.3 ranker + calibration | Needs step 1 labels | Coverage up at fixed precision |
| 6 | WS5 label mapper | Some labelling | New sectors' statement rows |
| 7 | WS7 second readers | Human approval | Extra safety on tables and prose |
| 8 | WS8 re-measure, scorecard, demo | No | Judges see real, measured numbers |

Targets on hold-out real documents: precision on filled mandatory fields ≥ 0.98; coverage ≥ 0.90 on RHPs (≥ 0.80 on DRHPs, where some fields do not exist); 100% page citation; 0 silent picks.

---

## 9. Demo angle for the judges

1. Load a document the system never saw. Show the fields filling, each with its page.
2. Show the "Needs review" list: "these 3 we were not sure of, here is why (check failed: fresh + OFS ≠ total)".
3. Open the scorecard: hold-out real documents, measured precision and coverage, method in one line.
4. Plant an error (change a price on one page): the cross-section check catches it.

---

## 10. Risks

| Risk | Mitigation |
| --- | --- |
| No people to label 40 documents | Start with 10 hold-out documents and the 25 mandatory fields only; pre-fill cuts time |
| Over-fitting rules to the new train set | Hold-out discipline (section 7) |
| NSE/BSE terms | Manual, low-volume downloads for internal evaluation; no redistribution |
| Judges forbid cloud AI | Every stream above works offline; WS7 LLM is optional |
| A model makes things worse | Gate per model; rule path stands in |

---

## 11. Scripts used for section 1 (re-run before quoting numbers)

- `PYTHONPATH=. python eval/extract/score_facts.py` and `score_financials.py` (Tonbo draft gold), `eval/extract/score_mandatory.py`.
- Coverage per document: a scratch script that runs `app.reading.pipeline.read_text_layer` on each sample PDF and checks which `fields/bank_field_map.yaml` keys are FOUND (after `fields/gold_key_map.yaml` translation). Turn it into `eval/extract/coverage_by_doc.py` as the first task of WS1.
- After any run: `git checkout -- docs/TRACEABILITY.md reports/public_release.md reports/sample_outputs reports/bench/extract.json reports/bench/extract_facts.json`.

---

## 12. Resume prompt (paste this into a new session)

```
Continue AURA-IPO in D:\aura-ipo-w\post-wave3 on branch integrate/post-wave3.
docs/build_status/notes/integrate_post-wave3.md and then docs/ACCURACY_PLAN.md in full.

Goal: raise mandatory-field accuracy on UNSEEN real offer documents, following docs/ACCURACY_PLAN.md
section 8, in order. Rework the existing code; do not rebuild it. Work until each step's exit test
passes, then commit and continue with the next step. Do not stop to ask unless a step says
"Needs a person" or needs a new package (ask first, D15).

Rules:
- Local commits only; never push, open a PR or merge.
- Tests first. Decimal for money and ratios; no float in calc, policy, extraction or output code.
- Real data only: values come from real public offer documents and are verified by a person before
  they score anything. Provisional labels may train, never score. Never edit eval/gold/*.csv drafts.
- Split by company; never tune on hold-out documents (ACCURACY_PLAN section 7).
- No company names in rules (D7); fix causes. No calendar dates in commits, docs or comments (D19).
- Banned: PyMuPDF, MinerU, docxtpl, GPL/AGPL/unknown licences, Marker/Surya, Nougat.
- Public PDFs: python tools/fetch_samples.py; never commit PDFs. Keep files on D:
  (TEMP=D:/dev-cache/tmp TMP=D:/dev-cache/tmp). Python: D:/aura-ipo/.venv/Scripts/python.exe,
  PYTHONUTF8=1, PYTHONPATH=. from backend/.
- Run black and ruff only inside backend/ on files you changed; mypy . from backend/.
- After test runs: git checkout -- docs/TRACEABILITY.md reports/public_release.md reports/sample_outputs
- Every deviation from the Spec gets an ADR (next number: check docs/adr/, 0042 was free).
- The AI never approves, never sets a verdict, never recommends. Keep "draft for review, not
  investment advice".
- After each step update PROGRESS.md, REMAINING_WORK.md, the branch notes and ACCURACY_PLAN.md
  (mark the step DONE with the measured numbers), then commit.
- Reply to me in short, simple English.

Start with step 0 (key join + eval/extract/coverage_by_doc.py), then step 2 (WS3.4 + WS3.5)
because it needs no labels, then WS1 tooling (scorer, prefill), then steps 3 and 4.
Use Tonbo, HDB and Encube as train documents; keep Harit as hold-out (never look at its
errors while writing rules). List in OPEN_ITEMS.md exactly which documents a person
must download and verify for WS1.
```

---

## 13. Sources

Research done for this plan (web, current to the time of writing). Items marked "(unverified)" were seen in search snippets only.

- FinanceBench: https://arxiv.org/abs/2311.11944
- Neuro-symbolic financial extraction, verbatim-number rule: https://arxiv.org/pdf/2603.04663
- Hierarchical fiscal tables, totals as verification: https://arxiv.org/pdf/2511.10659
- 10-K extraction, regex vs small LLMs: https://arxiv.org/pdf/2609.35864 (unverified)
- Schema-constrained decoding guarantees shape, not values: https://arxiv.org/pdf/2510.15727
- FinCriticalED, OCR errors on financial numbers: https://arxiv.org/pdf/2511.14998
- Docling report (MIT, CPU timings): https://arxiv.org/html/2408.09869v5 and https://arxiv.org/pdf/2501.17887
- TableFormer: https://arxiv.org/pdf/2203.01017 ; TABLET comparison: https://arxiv.org/pdf/2506.07015
- Table Transformer and cross-dataset results: https://github.com/microsoft/table-transformer , https://www.arxiv.org/pdf/2303.00716
- PubTables-v2 (multi-page tables): https://arxiv.org/html/2512.10888
- PaddleOCR 3 / PP-StructureV3 (Apache-2.0): https://arxiv.org/abs/2507.05595
- img2table (MIT): https://pypi.org/project/img2table
- Marker licence (weights non-commercial above a revenue limit): https://raw.githubusercontent.com/vikparuchuri/marker/HEAD/README.md
- FinTagging: https://arxiv.org/html/2505.20650v2 ; XBRLTagRec: https://arxiv.org/abs/2603.25263 ; FiNER: https://arxiv.org/abs/2203.06482
- iXBRL tagging thesis (BERT F1 0.82/0.90/0.99): https://tdr.lib.ntu.edu.tw/retrieve/3ae53903-2de4-49f9-b82e-a8e6f8b4be8b/ntu-113-2.pdf
- NSE XBRL: https://www.nseindia.com/static/companies-listing/xbrl-information ; BSE XBRL: https://bseindia.com/static/about/xbrl_info.aspx ; Ind AS taxonomy: https://in.xbrl.org/
- SEBI public issues: https://www.sebi.gov.in/filings/public-issues.html ; website policy: https://www.sebi.gov.in/website-policy.html
- NSE terms of use (no automated collection): https://www.nseindia.com/static/nse-terms-of-use
- MCA public documents: https://www.mca.gov.in/content/mca/global/en/mca/document-related-services/view-public-documents-v3/download-documents.html
- Chittorgarh disclaimer (no reuse without permission): https://www.chittorgarh.com/article/disclaimer-and-privacy-statement/238/
- Indian IPO text datasets (no field labels): https://huggingface.co/datasets/scholarly360/indian_ipo_prospectus_data , https://huggingface.co/datasets/sohomghosh/Indian_IPO_datasets
- Indian IPO prospectus research: https://arxiv.org/html/2412.16174v1 , https://aircconline.com/csit/papers/vol12/csit121905.pdf
- Filing volumes: https://www.business-standard.com/amp/markets/ipo/2025-the-ipo-juggernaut-rolled-on-defying-volatility-and-market-pullbacks-125122500016_1.html

---

## 14. Progress log (measured; newest last)

Coverage = bank mandatory fields with a FOUND value, out of 25 (not accuracy). From
`eval/extract/coverage_by_doc.py`. Rule since step 0: a field counts only when **every** key it
names is found, unless `bank_field_map.yaml` marks it `require: any` (total debt, objects).
This is stricter than the scratch script of section 1.1, so some counts drop.
Hold-out (Harit) is reported as a total only.

### Step 0 DONE: key join and coverage per document
- `fields/key_aliases.yaml`: reader keys joined to dictionary keys (price band ends, bid dates,
  pre/post offer shares, cash from operations, total equity, AS-format borrowings). Test: every
  alias target is a dictionary key and agrees with the EXACT rows of `gold_key_map.yaml`.
- `check_mandatory_fields` (the app's warning list) now resolves aliases; before, a price band
  read as `issue.price_floor` still raised "missing price band".
- `datasets/HOLDOUT.yaml`: split by company. Train: Tonbo, HDB, Encube. Validation: Monomark.
  Hold-out: Harit. `eval/extract/splits.py` refuses a company in two splits.
- Measured: Tonbo RHP 15/25, Tonbo DRHP 14/25, HDB DRHP 7/25, Encube DRHP 5/25, Harit (hold-out) 5/25.

### Step 2 DONE: cover facts by layout, document-type awareness (ADR-0042)
- `app/extract/facts_cover.py` reads the SEBI cover blocks "DETAILS OF THE OFFER TO PUBLIC" (fresh, OFS, total; shares and amounts; crore and lakh to million; `[●]` is NOT_DISCLOSED; a table whose type and cells disagree gives nothing) and "REGISTRAR TO THE OFFER" (one-line and wrapped names, former name kept). `merge_second_source` keeps both sources as candidates.
- Rules widened by cause: legal name (any-case CIN label), promoters (both cover wordings), pre/post offer shares (prior to / after the Offer, blank-aware), objects purpose (Net Proceeds sentence). Old Tonbo-shaped registrar rule removed.
- `bank_field_map.yaml`: `not_in_document_types`; coverage states FOUND, MISSING, NOT_IN_DOCUMENT_TYPE, BLANK_IN_DOCUMENT; mandatory warnings skip a field no document type of the deal can hold. `objects.purpose` counts for "objects of issue".
- Values checked by hand against the cover and Offer pages of the three train documents.
- Measured (found / not in doc type / printed blank, of 25): Tonbo RHP 16/1/3 (was 15), Tonbo DRHP 15/5/1 (14), HDB 11/5/2 (7), Encube 10/5/1 (5), Harit hold-out 5/4/1 (5; not examined).
- Tests: 611 passed (extract, reading, api, real-document run); mypy clean.
- Still missed on train documents: industry, offer-for-sale amount (Tonbo: blank in RHP), net worth (HDB, Encube), EBITDA, contingent liabilities, anchor fields (RHP), lot size/price band/dates in RHP.

### Step 1 tooling DONE (labelling needs a person)
- `eval/extract/real_gold.py`: gold file format, Decimal/text comparison, scorer (wrong counts double; abstention credited only where gold says absent; PROVISIONAL never scores), report per split. Rules fixed first in ADR-0043.
- `tools/gold/prefill.py` writes PROVISIONAL rows with page and agreement count; `tools/gold/check.py` validates files.
- Pre-filled train files in `eval/gold_real/` (Tonbo RHP 49 rows/31 with a value, Tonbo DRHP 50/30, HDB 43/18, Encube 37/10). Hold-out not pre-filled by the AI builder.
- `reports/real_gold.md`: "No verified real gold yet" until a person verifies. Documents to verify: `docs/build_status/OPEN_ITEMS.md`.

### Step 3 DONE (rule-based): chapter-aware ranking, offer-term checks
- Finding: three of the four train documents have no PDF bookmarks (one has bookmarks for its financial statements only), so the planned bookmark labels do not exist. The printed contents page is the label source, and the rule-based indexer (`app/reading/sections.py`) already uses it. It finds 26, 26, 24 and 22 of the 29 chapters on the Tonbo RHP, Tonbo DRHP, HDB and Encube (`eval/extract/section_accuracy.py`, train only). No ML tagger was trained: with these four documents there is too little labelled data to train or hold out honestly.
- `app/extract/chapter_rank.py`: a match inside the chapter that should hold the fact ranks first; a match elsewhere stays as a fallback (never a filter). Keys covered: objects, capital structure, basis for price. The section index was not called anywhere in the pipeline before; it is now passed to the fact rules.
- `app/extract/offer_checks.py`: amount sum, share count and price band agreement, filed as conflicts (see ADR-less note in the build notes).
- Measured coverage after the change (found of 25): Tonbo RHP 16, Tonbo DRHP 15, HDB 11, Encube 10, hold-out total 5. Unchanged, as expected; the change affects which page is primary, not whether a field is found. No accuracy gain is claimed: there is no verified real gold yet to score it against.

### Verified-answer metric (AI reviewer, not bank-verified)
- A row is correct only if value, period and page all match. A stub, a full year and a point-in-time column are separate periods. Fields blank or not in the document type are left out of the count and listed.
- Keys: `eval/gold/verified/` (four train documents and the Monomark validation split), `eval/gold/verified_holdout/` (the sealed hold-out, scored once). One AI reviewer read each answer off the printed page; every answer is anchored to the pages where its label prints the value. See ADR-0047.
- Results are in `reports/accuracy_verified.md` and `reports/accuracy_holdout.md`. The hold-out scored 6 of 14 (42.9%); three of the misses had the right value cited from a different page than the key's anchor, so part of that gap is key strictness, not reading. The hold-out is now used up for rule-writing.
- The 100% on the train documents is not evidence of accuracy on new documents: the rules were written with them in view.

### Wave 4 (measured on keyed rows; answer key is an AI review, not a bank person)
- Train 99 of 99 (5 documents), DEV 179 of 181 (recall 98.9%, precision 100.0%, 10 documents; the fix set, so in-sample).
- **Sealed hold-out, scored once: 163 of 179 rows on 9 unseen documents, recall 91.1%, precision 97.6%.** The 95% target is not met on unseen documents. Causes are in `reports/accuracy_holdout.md`. That set is burnt.
- The gap between DEV (98.9%) and unseen (91.1%) is the size of the over-fit to the fix set; plan the next round on the hold-out cause types and a new sealed set.

### Wave 5, Lane 1 (extraction rules; answer key is an AI review, not a bank person)
- Rules added (ADR-0052): diluted and basic EPS from every printed place (merged rows split, note letters stripped, issue-price and accounting-ratio tables read from page text); contingent liabilities (printed total only, else components labelled "calculated, for review"); period-header layouts (abbreviated months, two-digit years, starred days and years); cover wording (revised fresh-issue size, wrapped legal name, lead-manager heading variants); cross-check failures now flag candidates, cap confidence and open an exception.
- In-sample: train 99 of 99, dev 181 of 181 (dev is the fix set; not an unseen number).
- **New sealed set, scored once after the rules were frozen: 144 of 225 rows, 10 documents, recall 64.0% (95% interval 57.5% to 70.0%), precision 82.8% (144 of 174 shown).** The 95% target is not met. The set mixes banking and finance issuers and one scanned document, so it is harder than the earlier hold-out (91.1% on 9 documents); the two numbers are different sets, not a trend. Details: `reports/accuracy_sealed_w5.md`. The set is now used up.
- Nothing in this plan claims 95% on unseen documents.

### Wave 6 (answer keys are an AI review, not a bank person)
- DEV2 (burnt wave-5 set) used as development data; pool of 25 documents at 482/505 = 95.4%, precision 97.8%. In-sample.
- Leave-one-group-out fold G1: 93.3% → 96.2% (partly clean). Other folds were burnt by reading DEV2 errors.
- **Fresh unseen set W6, keys first, rules hash locked, scored once: 194/247 = 78.5% (95% interval 73.0–83.2), precision 91.9%.** Reserve, once: 63/87 = 72.4%. Pooled unseen first looks: 401/559 = 71.7%.
- Naive float + regex baseline on the same keys: W6 36.4%, reserve 31.0%.
- Lesson: in-sample and fold numbers in the mid-90s carried over to about 78% on new documents. The gap is layout variety (SME statements, NBFC wording, side-by-side bases, contingent summaries without totals), not unit or arithmetic errors.
- The 95% target on unseen documents is not met. Next: fix the W6 causes, then a fresh set W7, scored once.

### Wave 7: AI fallback reader, two-reviewer keys, fresh unseen set W7 (keys: AI review (two independent reviewers), not a bank person)
- AI fallback reader with code verification (ADR-0055): runs only for empty mandatory fields or second-reader disputes, sends 2 to 5 public pages, and keeps a value only if code finds the exact number beside an allowed label in the right period column. Shown as `AI_ASSISTED_VERIFIED`, confidence 0.70, never auto-approved.
- Generic rule fixes (synthetic tests): shareholders' funds / owners' equity / explicit Net Worth row; contingent liabilities without a Total row and split headers; NBFC wording ("Profit after tax for the period/ year", roman-numbered rows); cover legal-name variants and fresh-share-only covers; text-line fill and net-worth-from-equity fallback (flagged for review).
- Development pool after the fixes (in-sample): train+dev 280/280 (285/285 once the June 2026 Tonbo rows were added); DEV2 202/225 (89.8%), 203/225 (90.2%, precision 94.9%) after the second-reader header fix; burnt W6 231/247 (93.5%, precision 97.9%).
- Keys: reviewer A (page text) plus reviewer B (`LLM_MODEL_JUDGE`, blind); a row counts only if both agree and the builder anchors it (ADR-0056). W7 agreement: 184 of 217 rows (84.8%); disputes in `reports/key_disputes.md`.
- **Fresh unseen set W7 (10 documents: 3 bank/NBFC, 3 SME, 4 mainboard), locked, scored once per mode:**
  - rules only: 167/184, recall 90.8% (95% Wilson 85.7–94.2), precision 99.4% (167/168);
  - AI-assisted: 173/184, recall 94.0% (89.6–96.6), precision 99.4% (173/174); AI cost 0.0083 USD per document;
  - wrong values shown: 1 in each mode, none with a doubt flag.
- Tonbo (training, the development document): 30/30 in both modes, including the June 2026 quarter.
- The 95% target on unseen documents is **not met** in either mode (AI-assisted is 94.0%, interval 89.6–96.6). Two rule fixes came after W7 scoring (from the Tonbo walk-through); W7 is now burnt.
