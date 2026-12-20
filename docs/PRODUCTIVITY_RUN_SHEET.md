# Productivity run sheet

One sheet per run. Print it or copy it, fill it during the run, then type the numbers into the CSV with the commands at the bottom. Rules come from `docs/build_status/PRODUCTIVITY_PROTOCOL.md`: **measure, never estimate**; a blank stays blank; only rows marked `MEASURED` count.

## Before the run

| Item | Fill in |
|---|---|
| IPO (`tonbo`, `hdb`, ...) | |
| Mode (`manual` or `tool`) | |
| AI mode (`n/a` for manual; `off`, `local`, `cloud`, `hybrid`, `auto`, `replay` for tool) | |
| Operator (role or initials, no names) | |
| Document SHA-256, first 12 characters (`certutil -hashfile <file> SHA256` or the vault record) | |
| Mandatory field list used (same list for both runs) | |
| Starting state checked: blank workbook and template (manual) or a new, empty deal (tool) | yes / no |

## Stopwatch points

Start the stopwatch once and read the clock at each point. Write the clock reading, not a guess. A stage's time is its end reading minus its start reading.

| # | Stage (`stage` column) | Starts when | Ends when | Clock at start | Clock at end | Seconds |
|---|---|---|---|---|---|---|
| 1 | `ingest_parse` | The document is opened (manual) or uploaded (tool) | The pages can be read and searched | | | |
| 2 | `extract_verify` | Reading for the first mandatory field begins | Every mandatory field is filled or marked "Not available", with its page | | | |
| 3 | `calc_policy` | The first ratio is calculated | Every formula and policy rule has a result | | | |
| 4 | `conflict_review` | The first disagreement between sources is looked at | Every disagreement is settled with a reason or left open on purpose | | | |
| 5 | `outputs_draft` | Writing the working and note begins | Working, note and exception list are ready for the checker | | | |
| | `total` | Point 1 starts | Point 5 ends | | | |

Record either the five stages or `total`, not both added together. In the tool run, the maker's own review and exception triage time is part of the stages above.

## At the end

| Count | Fill in |
|---|---|
| `fields_completed`: mandatory fields filled or marked "Not available" | |
| `citations_verified`: fields whose page (or cell) citation was checked against the document | |
| `exceptions_count`: open exceptions or flagged items at the end | |
| `status`: `MEASURED` (every reading taken), `PARTIAL` (some missing) or `BLOCKED` (could not finish) | |
| Notes: interruptions, environment, blocker reason | |

## File to fill

Type each row into `reports/productivity_timings.csv` with the recorder, then build the summary:

```powershell
python eval/scoring/productivity_timer.py record --csv reports/productivity_timings.csv --date <run date> --operator <initials> --ipo <ipo> --mode <manual|tool> --ai-mode <mode> --stage <stage> --seconds <seconds> --fields <count> --citations <count> --exceptions <count> --status <MEASURED|PARTIAL|BLOCKED>
python eval/scoring/productivity_timer.py summary --csv reports/productivity_timings.csv --md-out reports/productivity_summary.md --json-out reports/productivity_summary.json
```

The summary prints `not measured` until both a `manual` and a `tool` row marked `MEASURED` exist for the same IPO. It never fills in a missing baseline.
