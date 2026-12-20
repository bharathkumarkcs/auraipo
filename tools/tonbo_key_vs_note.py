"""Compare the Tonbo answer key with (1) reviewer B and (2) the bank analyst's note. COUNTS ONLY.

(1) Reviewer B (eval/gold/judge_tonbo/Tonbo_RHP_2026-10_BSE.json, blind, LLM_MODEL_JUDGE) against the
    key rows of the fields B was asked: agreed / B printed another value / B silent.
(2) The analyst's note in the git-ignored bank package (BANK_PACKAGE_DIR, default bank_package/):
    for each numeric key row, is the same figure printed in the note (as in the key, or converted
    from INR million to crore)? Only counts are printed or written; no bank text or figure leaves
    the bank package.

Run from repository root:  python tools/tonbo_key_vs_note.py [--write]
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KEY = ROOT / "eval" / "gold" / "verified" / "Tonbo_RHP_2026-10_BSE.csv"
JUDGE = ROOT / "eval" / "gold" / "judge_tonbo" / "Tonbo_RHP_2026-10_BSE.json"
NOTE_NAME = "Tonbo imaging India limited.docx.txt"
REPORT = ROOT / "reports" / "tonbo_key_check.md"
CRORE_PER_MILLION = Decimal("0.1")
LABEL = "AI review (two independent reviewers), not a bank person"


def number(text: str) -> Decimal | None:
    raw = str(text).replace(",", "").replace("₹", "").replace("*", "").strip()
    negative = raw.startswith(("(", "-"))
    try:
        value = Decimal(raw.strip("()-").strip())
    except InvalidOperation:
        return None
    return -value if negative else value


def key_rows() -> list[dict[str, str]]:
    lines = [ln for ln in KEY.read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    return list(csv.DictReader(lines))


def reviewer_b_counts(rows: list[dict[str, str]]) -> tuple[int, int, int]:
    answers = json.loads(JUDGE.read_text(encoding="utf-8")).get("answers", {})
    agreed = other = silent = 0
    for row in rows:
        if row["key"] not in answers:
            continue
        period = "STATIC" if row["period"] == "STATIC" else row["period"]
        seen = [
            b for b in answers[row["key"]]
            if isinstance(b, dict) and (period == "STATIC" or str(b.get("period_end")) == period)
        ]  # fmt: skip
        mine = number(row["value"])
        if any(
            (mine is not None and number(str(b.get("value"))) == mine)
            or str(b.get("value", "")).strip().lower() == row["value"].strip().lower()
            for b in seen
        ):
            agreed += 1
        elif seen:
            other += 1
        else:
            silent += 1
    return agreed, other, silent


def note_numbers(text: str) -> set[Decimal]:
    out = set()
    for token in re.findall(r"\(?-?\d[\d,]*\.?\d*\)?", text):
        value = number(token)
        if value is not None:
            out.add(abs(value))
    return out


def note_counts(rows: list[dict[str, str]]) -> tuple[int, int, int, int] | None:
    folder = Path(os.environ.get("BANK_PACKAGE_DIR", ROOT / "bank_package")) / "derived"
    note = folder / NOTE_NAME
    if not note.is_file():
        return None
    printed = note_numbers(note.read_text(encoding="utf-8", errors="replace"))
    numeric = same = converted = 0
    for row in rows:
        value = number(row["value"])
        if value is None or row["key"].startswith(("issuer.", "issue.type")):
            continue
        numeric += 1
        value = abs(value)
        if value in printed:
            same += 1
        elif (value * CRORE_PER_MILLION).quantize(Decimal("0.01")) in printed:
            converted += 1
    return numeric, same, converted, numeric - same - converted


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    rows = key_rows()
    agreed, other, silent = reviewer_b_counts(rows)
    asked = agreed + other + silent
    lines = [
        "# Tonbo answer key check (training document)",
        "",
        f"Key: {LABEL}. Tonbo is the development document; these numbers are not an unseen test.",
        "",
        f"- Key rows: {len(rows)} (including the June 2026 quarter).",
        f"- Reviewer B (blind) on the {asked} rows of fields it was asked: agreed {agreed}, "
        f"printed another value {other}, silent {silent}.",
    ]
    counts = note_counts(rows)
    if counts is None:
        lines.append("- Bank analyst note: not available on this machine (bank package missing).")
    else:
        numeric, same, converted, absent = counts
        lines.append(
            f"- Bank analyst note (counts only, no figures copied): of {numeric} numeric key rows, "
            f"{same} are printed in the note as in the key, {converted} after converting INR million "
            f"to crore, {absent} are not printed in the note (the note need not carry every field)."
        )
    text = "\n".join(lines) + "\n"
    sys.stdout.write(text)
    if args.write:
        REPORT.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
