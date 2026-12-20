# Offline evaluation (P8.10)

Run: `python eval/offline/run.py`. 20 questions: 16 corrected evaluation questions (Maharashtra DRHP) + 4 field questions on the HDB DRHP.
Retrieval: hybrid index (hashing embedder), top 2 pages (max 1800 chars each) shown to the model; flagged text removed. Temperature 0.
Valid quote (model's page) = the quote is on the page the model named. Valid quote (page found by code) = the quote is verbatim on exactly one shown page, whatever page the model named; it is never counted when the quote is paraphrased. Gold page = cited page is a gold page. **Neither is answer correctness**: no answer was compared with a verified value.

| Provider | Questions | Parsed | Answered | Valid quote (model's page) | Valid quote (page found by code) | Cites a gold page | Found page is a gold page | Mean s | Median s | Max s | Total s |
|---|---|---|---|---|---|---|---|---|---|---|---|
| stub (deterministic, extractive) | 20 | 20 | 20 | 20 / 20 | 18 / 20 | 5 / 20 | 5 / 20 | 0.0 | 0.0 | 0.0 | 0.0 |
| ollama qwen2.5:1.5b (local, prompt v2) | 20 | 19 | 17 | 3 / 20 | 15 / 20 | 1 / 20 | 3 / 20 | 6.47 | 5.25 | 32.65 | 129.4 |

**stub (deterministic, extractive) failures:** none

**ollama qwen2.5:1.5b (local, prompt v2) failures:** Q1: quote is on another shown page; Q2: quote is on another shown page; Q3: no answer (null); Q4: quote is on another shown page; Q5: quote is on another shown page; Q7: quote not on cited page; Q9: quote is on another shown page; Q10: quote is on another shown page; Q11: quote is on another shown page; Q12: quote not on cited page; Q13: quote is on another shown page; Q15: quote is on another shown page; Q16: ALL_PROVIDERS_FAILED; hdb-drhp:fin.finance_costs: quote is on another shown page; hdb-drhp:fin.net_worth: no answer (null); hdb-drhp:fin.pat: quote is on another shown page; hdb-drhp:fin.pbt: quote is on another shown page

## Offline template-only vs AI-assisted comparison (counts and differences only)

Offline mode (`Mode.OFF`) skips all AI calls, emits `TEMPLATE_ONLY` sections with verified facts and page lists only, and limits field extraction to deterministic rule readers.
AI-assisted runs propose `DRAFT_AI` / `PROPOSED` items when a provider emits verifiable quotes passing the citation and judge checks (with `Mode.OFF` fallback whenever structured output fails or the model is unreachable).

| Section | Offline status | Offline AI sentences | AI-assisted status | AI-assisted sentences | Note |
|---|---|---|---|---|---|
| risk | TEMPLATE_ONLY | 0 | DRAFT_AI (stub) | 0 | offline template_only=True, pages=0 |
| litigation | TEMPLATE_ONLY | 0 | DRAFT_AI (stub) | 2 | offline template_only=True, pages=2 |
| objects | TEMPLATE_ONLY | 0 | DRAFT_AI (stub) | 2 | offline template_only=True, pages=2 |
| strengths | TEMPLATE_ONLY | 0 | DRAFT_AI (stub) | 2 | offline template_only=True, pages=2 |

- Field difference summary (20-question eval set): offline template-only mode returns 0 AI-generated field values (rules only, verified locally); stub extractive pipeline returns 20/20 valid quotes and 5/20 matching a gold page without any model call.

## Reading these numbers
- The stub copies a line from the shown text, so its quotes are valid by construction. It proves the pipeline (retrieve, ask, parse, verify), not any model quality.
- The model often copies a sentence correctly but names the wrong page, so two numbers are shown: the quote on the page the model named, and the quote found verbatim on exactly one shown page by code. A found quote is not a correct answer; compare the gold-page columns.
- `qwen2.5:1.5b` is far too weak for facts: treat its answers as a smoke test of speed and format only. Do not use it for extraction or for any number in a note.
- Cloud models could not be run: no keys are used or stored in this work, and no company text may leave the machine. Their quality and speed are unknown here (UNSURE).
- No model was downloaded; the model already on this machine was used. Small samples (20 questions) give no statistical claim.
