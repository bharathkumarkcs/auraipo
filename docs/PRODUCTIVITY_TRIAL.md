# Productivity trial: what is measured and what is not

The brief asks for at least 60% less first-draft time. That needs two timed runs of the same IPO:
one by hand, one with the tool. The brief gives no manual baseline, and nobody on this build has
timed a manual run. **No manual time is claimed here, and none is invented.**

## Measured (machine time only)
- Reading a 554-page offer document with a text layer: about 16 seconds (extract and tables).
- Policy engine, calculations, workbook and note build: seconds, on the sample deal.
- The scripted walk through a whole deal (`tools/walkthrough.py`, 13 steps) finishes in well under a minute.
These are machine seconds. They do not include the reviewer's checking time, which is the larger part.

## How to finish the measurement (about two hours of one person's time)
1. Print `docs/PRODUCTIVITY_RUN_SHEET.md`. Follow `docs/build_status/PRODUCTIVITY_PROTOCOL.md`.
2. Time a manual run on one IPO, then a tool run on the same IPO with the same mandatory field list.
3. Type the seconds into the CSV with the commands at the bottom of the run sheet.
4. Saving = (manual total - tool total) / manual total. Target: 0.60 or more.

Blank timing sheet for the person who runs it: `docs/PRODUCTIVITY_TIMING_SHEET.csv` (Tonbo, manual run,
tool run with AI off, tool run with AI on; every cell blank until a clock is read).

## Break-even
If the tool run is T_tool = machine time + reviewer time, the target is met when
T_tool <= 0.40 x T_manual. Reviewer time is what the 100% traceable page link is meant to cut: each
value opens on its source page, so checking is a glance, not a search.

## Tool-side active time from the audit chain (`tools/active_time.py`)
The tool adds the gaps between one reviewer's audit events and caps each gap at 10 minutes, so a
coffee break does not count. Use it after a tool run:
`python tools/active_time.py --db backend/<database file> --deal <deal id>`
or, with the audit list saved from `GET /api/v1/deals/<id>/audit`:
`python tools/active_time.py --json audit_items.json`.
Tests: `backend/tests/unit/test_active_time_tool.py` (synthetic times; a 61-minute pause counts as 10).

Status: the tool is built and tested. It has **not** yet been run on three real deals, because that
needs a person to review them in the app. No tool-side minutes and no saving are claimed here.
The manual baseline is still "needs a timed manual run".

## Manual run, step by step (for the person who times it)
1. Pick one public IPO document and one fixed list: the 25 bank fields (`fields/bank_field_map.yaml`).
2. Start a stopwatch. Fill the Excel working and the Word note by hand: find each value, type it, note the page, calculate, write the sections. Stop when the first draft is complete. Write down the minutes.
3. A day later, open the same document in the tool. Review every value (accept or correct), approve, generate the note. Read the active minutes with the command above.
4. Saving = (manual minutes - tool minutes) / manual minutes. The target is 0.60 or more. Repeat on at least three documents and report all three, not the best one.
