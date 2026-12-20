# ADR-0051: Footing checks in the reading job; second reader not adopted

Status: accepted

## Context

1. `check_footings` existed but nothing called it, so a statement whose totals did not foot was
   never raised (Playbook WP2 step 4).
2. The brief asks for a blind second reader (a local open model) whose answer is kept only when its
   quote is on the page and contains the value, with a three-column table (code only, model only,
   both) on DEV, and the model kept only if it raises recall without lowering precision.
3. Key figures (EBITDA, PAT, net worth) are often printed inside an income table, where the
   statement label rules had no mapping for them.

## Decision

1. `read_text_layer` now runs `check_footings` on the statement candidates and returns the results
   in `PipelineResult.footings`. Every term of a failed identity is flagged `FOOTING_FAIL` (the
   confidence score stays "none claimed", so the flag is the lowering). The reading job opens one
   conflict per failed identity with the existing `conflict_items_from_footing`, so a person sees
   it in the exception report. A passing or not-checked identity raises nothing. No value is
   changed or hidden.
2. A second reader already exists as Reader B (`app/rag/reader_b.py`) behind the one gateway
   (`app/llm/router.py`: mode off by default, kill switch, local-only provider, every call logged
   through the sink, quote and value checked by `verify_candidate`). `eval/extract/second_reader_dev.py`
   runs it blind (one printed page and a field key, never the answer) against the DEV keys.
   The model on this machine is `qwen2.5:1.5b` (Apache-2.0, licence read from the model's own
   bundle). **The DEV run did not finish:** a page of an offer document is long, the default
   context of that model truncates it, and the machine ran out of memory during the run. There is
   no three-column table, so the rule "keep the model only if it raises recall without lowering
   precision" cannot be met on evidence. **The second reader stays OFF.** Nothing in the accuracy
   numbers uses a model. The code path and the check are in place for a machine with enough memory.
3. `map_label` maps the exact summary labels `net worth`, `ebitda` and `pat` inside a P&L or
   balance table. Longer labels and every other summary label are unchanged.

## Consequences

- A document whose totals do not foot now shows an exception instead of a silent number.
- No new package. `qwen2.5:1.5b` is not a dependency of the product.
- Anyone who wants the model column must run `second_reader_dev.py` on a machine with at least
  16 GB free and a larger context setting, then record the table in `docs/MODEL_CARDS.md`.
