# Timed Manual Run vs Tool-Assisted First Draft (Target 6)

This run sheet measures **Target 6 (at least 60% less first-draft preparation time)**.
Do not invent timings. Every timing below must be recorded live with a stopwatch by the banker or analyst performing the run.

## Run metadata

| Field | Manual baseline | Tool-assisted run |
|---|---|---|
| Deal / Issuer name | | |
| Document type & pages (RHP / DRHP) | | |
| Board (Mainboard / SME) | | |
| Who (name & role) | | |
| Stopwatch start time (HH:MM:SS) | | |
| Stopwatch stop time (HH:MM:SS) | | |
| Total elapsed minutes | | |
| First-draft time reduction (percent less time) | — | `(1 - tool_minutes / manual_minutes) * 100` |

## How to run the tool timer

Use `tools/active_time.py` to measure active human review time from the audit trail (excluding idle gaps):

```powershell
D:\aura-ipo\.venv\Scripts\python.exe tools/active_time.py --deal <deal_id>
```

Record the reported active minutes in `tool_minutes` below, alongside the stopwatch elapsed time.

## Blank results table (to be filled live by a person; never invent numbers)

| Deal | Board | Manual minutes (`manual_minutes`) | Tool minutes (`tool_minutes`) | Percent less time (`1 - tool_minutes / manual_minutes`) | Target 6 (>= 60%) |
|---|---|---|---|---|---|
| | | | | | |
| | | | | | |
| | | | | | |

## Rules for a fair comparison

1. Both runs start from the same offer document PDF and produce the same four first-draft artefacts:
   - Financial & offer-structure working (Excel)
   - Appraisal / IC note (Word / PDF)
   - Policy-check summary (applicable limits, breaches, and doubts)
   - Exception list (missing, conflicting, or unverified items)
2. Do not count time spent waiting for a network download of the PDF. Start the clock when the PDF is open on disk.
3. Pause the clock only for unrelated interruptions (record pause/resume times in Notes).
4. In the tool-assisted run, count **all** human time: upload, reading wait (if watched), reviewing facts, resolving/logging conflicts, entering bank-only figures, running checks, and generating the draft pack.

## Step-by-step timing log

### A. Manual baseline (without AURA-IPO)

| Step | What the banker does | Start (HH:MM:SS) | Stop (HH:MM:SS) | Elapsed (min) | Notes / friction |
|---|---|---|---|---|---|
| M1 | Locate cover facts (issuer, offer size, fresh/OFS, BRLMs, registrar) | | | | |
| M2 | Transcribe 3-year + stub financials (revenue, PAT, EBITDA, CFO, net worth, EPS, contingent liabilities) into Excel | | | | |
| M3 | Compute valuation, leverage, and margin ratios in Excel | | | | |
| M4 | Cross-check policy limits (ICDR, SCRR, RBI/bank limits) and note breaches/doubts | | | | |
| M5 | Draft the IC note sections with page citations | | | | |
| M6 | Compile the exception list | | | | |
| **Total** | **Manual first-draft total** | | | | |

### B. Tool-assisted run (with AURA-IPO)

| Step | What the banker does | Start (HH:MM:SS) | Stop (HH:MM:SS) | Elapsed (min) | Notes / friction |
|---|---|---|---|---|---|
| T1 | Create deal and upload offer document (`Deal Room`) | | | | |
| T2 | Run extraction and wait for fact table (`Review facts`) | | | | |
| T3 | Review extracted facts: verify printed value & unit beside stored value, accept/correct with reason | | | | |
| T4 | Review `Facts that disagree` (`Conflict court`) and record rationale | | | | |
| T5 | Enter bank-only figures, run `Numbers and checks`, and inspect rule changes | | | | |
| T6 | Build & download draft Excel working, Word/PDF note, exception report, and audit trail (`Download`) | | | | |
| **Total** | **Tool-assisted first-draft total** | | | | |

## Sign-off

- Recorded by:
- Verified by:
- Outcome: `[ ] Target 6 met (>= 60% reduction)` / `[ ] Target 6 not met (< 60% reduction)` / `[ ] Incomplete`
