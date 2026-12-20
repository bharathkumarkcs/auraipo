# ADR-0055: AI fallback reader with code verification

Status: accepted. Extends: ADR-0051 (second reader), Spec Section 10 (AI router), AC-EX-1 (both modes).

## Context
On fresh documents the rules miss fields whose wording or layout they never saw (W6: 194/247). The
specification allows AI to read, but never to decide, and asks for accuracy in both deterministic and
AI-assisted modes. The router (`app/llm/router.py`) already has modes, a kill switch, a privacy gate,
budgets and failover, but the scored reader did not use it.

## Decision
1. **Where it runs.** `backend/app/reading/ai_fallback.py` runs after the rules, only for mandatory
   fields (revenue, PAT, diluted EPS, CFO, net worth, contingent liabilities, disclosed EBITDA, fresh and
   OFS share counts) that the rules left empty for a reporting period, or where the blind second reader
   disagreed with the rules.
2. **What it sends.** Only the 2 to 5 candidate pages for the field (text, chosen by label hits and by
   pages where the rules already read the same field), of a document labelled PUBLIC. Never a whole
   PDF, never bank_package or policy text. Role EXTRACTION (`LLM_MODEL_EXTRACTION`), temperature 0, JSON
   out: field, period end, value as printed, unit, page, label as printed.
3. **Code verification** (`backend/app/reading/ai_verify.py`). A proposal is kept only if, on a page
   that was sent: the label is printed and is an allowed label for the field (for example "profit
   before tax" is refused for PAT); the exact number is on the label's line (or the next line when the
   label line has no figures); for a period field the number is in the column whose header date is the
   claimed period (calendar dates, "Fiscal 2026", or a month line followed by a year line); the unit is
   allowed for the field and printed on the page. Rejections carry a reason code and become exceptions.
4. **How it is shown.** A kept value is a new candidate flagged `AI_ASSISTED_VERIFIED`, confidence 0.70
   (`ai_assisted_verified`, below a rule reading at 0.90), excerpt "AI-assisted, verified on page N". It
   is never approved automatically. In a slot where the two readers disagree the AI adds no value; it
   adds `AI_SECOND_OPINION` plus `AI_AGREES_WITH_RULE` or `AI_DIFFERS_FROM_RULE` to the rule value, and the
   reviewer decides. Cross-section checks run again on the merged list.
5. **Cost and safety.** Answers are cached by (document SHA-256, pages, field, prompt version), so reruns
   cost nothing. A per-document cap (`LLM_PER_DOC_BUDGET_USD`, default 0.25) and the daily budget
   (`LLM_DAILY_BUDGET_USD`, kept on disk across runs) stop calls; the rest of the document stays
   deterministic. `LLM_MODE=off` or `AI_KILL_SWITCH` gives the deterministic result unchanged. The key is
   read only by the LiteLLM provider from the environment; the module never reads, logs or stores it.
6. **Scoring.** `eval/extract/score_verified.py --ai` scores the AI-assisted mode; the report adds the
   calls, cache hits, values kept and rejected, and cost per document. The prompt hash
   (`eval/extract/rules_hash.py prompt_hash`) is frozen with the rules hash in a locked unseen set.

## Consequences
- AI can only add values that a person could find printed on the cited page; it cannot invent a number,
  move it to another period or change a rule value. It can still pick the wrong printed row (for example
  standalone instead of consolidated); such values are labelled AI-assisted for the reviewer.
- No new package: LiteLLM (MIT) was already a dependency.
- Tests: `backend/tests/unit/reading/test_ai_fallback.py` (SYNTHETIC pages, mocked provider, no network):
  invented number, wrong page, wrong period, wrong label, unit not printed, budget stop, cache, key never
  in logs, deterministic mode unchanged, non-public document never sent, malformed output dropped.
