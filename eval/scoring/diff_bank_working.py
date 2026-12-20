"""Diff the scenario tables of the bank's sample IPO working against our engine (FM-70).

The bank file is CONFIDENTIAL: it is read at run time from BANK_PACKAGE_DIR (or --workbook) and the
result is written to a git-ignored folder. Nothing from it is copied into tracked files.

A scenario block is a heading "If N times oversubscription", a header row (applied amount,
expected subscription times, expected allotment) and rows below it. For each row our value is
applied amount / subscription times (FM-70), in Decimal. A row is MATCH when equal to the printed
allotment to 9 decimals (the sheet stores floats), DIFFERENT otherwise. A row whose subscription
multiple differs from its block heading is flagged HEADING_DIFFERS (an observation about the
sheet, not an error of ours).

Run from backend/:  PYTHONPATH=. python ../eval/scoring/diff_bank_working.py --out <file.md>
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.calc.engine import Fact, evaluate  # noqa: E402

WORKING_SHEET = "IPO working"
TOLERANCE = Decimal("0.000000001")
HEADING = re.compile(r"if\s+(\d+(?:\.\d+)?)\s+times", re.I)


@dataclass(frozen=True)
class Row:
    cell: str
    applied: Decimal
    times: Decimal
    printed: Decimal
    ours: Decimal
    status: str
    note: str


def _dec(value: Any) -> Decimal | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        return Decimal(str(value))
    except ArithmeticError:
        return None


def _ours(applied: Decimal, times: Decimal) -> Decimal:
    facts = {
        "application_shares": Fact(applied, "bank-working", period_kind="STATIC"),
        "oversubscription_multiple": Fact(times, "bank-working", period_kind="STATIC"),
    }
    result = evaluate("FM-70", facts)
    if result.value is None:
        raise ValueError(f"FM-70 blocked: {result.reason}")
    return Decimal(result.value)


def scenario_rows(sheet: Any) -> list[Row]:
    rows: list[Row] = []
    heading: Decimal | None = None
    for row_no, excel_row in enumerate(sheet.iter_rows(min_col=1, max_col=5), start=1):
        cells = {letter: c.value for letter, c in zip("ABCDE", excel_row, strict=False)}
        for value in cells.values():
            match = HEADING.search(value) if isinstance(value, str) else None
            if match:
                heading = Decimal(match.group(1))
        applied, times, printed = (_dec(cells.get(k)) for k in ("B", "C", "D"))
        if (
            applied is None or times is None or printed is None or times < 1
        ):  # a multiple below 1 is a return-on-investment row, not a scenario
            continue
        if not isinstance(cells.get("B"), (int, float)) or not isinstance(
            cells.get("C"), (int, float)
        ):
            continue
        ours = _ours(applied, times)
        matches = abs(ours - printed) <= TOLERANCE
        note = ""
        if heading is not None and heading != times:
            note = f"HEADING_DIFFERS: block says {heading} times, row uses {times}"
        rows.append(
            Row(
                f"{WORKING_SHEET}!B{row_no}:D{row_no}",
                applied,
                times,
                printed,
                ours,
                "MATCH" if matches else "DIFFERENT",
                note,
            )
        )
    return rows


def funding_block(sheet: Any) -> list[str]:
    """Interest loss, capital gain and net gain rows (FM-71, FM-74, FM-75), days implied by the sheet."""
    cells = {
        c: sheet[c].value
        for c in ("B121", "C121", "D121", "B122", "C122", "D122", "D123")
    }
    values = {k: _dec(v) for k, v in cells.items()}
    if any(v is None for v in values.values()):
        return ["Funding block not found in the expected cells."]
    amount, rate, loss = values["B121"], values["C121"], values["D121"]
    gain, net = values["D122"], values["D123"]
    assert (
        amount
        and rate is not None
        and loss is not None
        and gain is not None
        and net is not None
    )
    days = (loss * 36500 / (amount * rate * 100)) if rate else Decimal(0)
    whole = days > 0 and abs(days - days.to_integral_value()) < Decimal("0.000001")
    facts = {
        "proposal_amount": Fact(amount, "bank-working", period_kind="STATIC"),
        "funding_rate_pct": Fact(-rate * 100, "bank-working", period_kind="STATIC"),
        "blocked_days": Fact(
            days.to_integral_value(), "bank-working", period_kind="STATIC"
        ),
    }
    cost = evaluate("FM-71", facts)
    lines = [
        f"Implied blocked days {days:.4f} ({'whole number' if whole else 'not whole'})."
    ]
    if cost.value is not None:
        diff = abs(Decimal(cost.value) + loss)
        lines.append(
            f"FM-71 funding cost {Decimal(cost.value):.9f} against printed {-loss:.9f}: "
            f"{'MATCH' if diff <= TOLERANCE else 'DIFFERENT'}."
        )
        lines.append(
            f"Net gain {gain + loss:.9f} (printed gain plus printed loss) against printed {net:.9f}: "
            f"{'MATCH' if abs(gain + loss - net) <= TOLERANCE else 'DIFFERENT'}."
        )
    return lines


def render(rows: list[Row], extra: list[str] | None = None) -> str:
    different = [r for r in rows if r.status != "MATCH"]
    flagged = [r for r in rows if r.note]
    lines = [
        "# Bank sample working: scenario tables against FM-70 (CONFIDENTIAL, local only)",
        "",
        f"Rows compared: {len(rows)}. Match: {len(rows) - len(different)}. Different: {len(different)}.",
        f"Rows whose multiple differs from the block heading (observation about the sheet): {len(flagged)}.",
        "",
        "| Cells | Applied | Times | Printed | Ours | Result | Note |",
        "|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {r.cell} | {r.applied} | {r.times} | {r.printed:.6f} | {r.ours:.6f} | {r.status} | {r.note} |"
        for r in rows
    ]
    if extra:
        lines += ["", "## Funding cost and net gain", "", *extra]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--workbook", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    path = args.workbook
    if path is None:
        base = Path(os.environ.get("BANK_PACKAGE_DIR", ROOT / "bank_package"))
        found = sorted((base / "original").rglob("*.xlsx"))
        if not found:
            print("bank working not found; set BANK_PACKAGE_DIR", file=sys.stderr)
            return 1
        path = found[0]
    book = load_workbook(path, data_only=True, read_only=True)
    try:
        rows = scenario_rows(book[WORKING_SHEET])
        extra = funding_block(book[WORKING_SHEET])
    finally:
        book.close()
    args.out.write_text(render(rows, extra), encoding="utf-8")
    print(render(rows, extra).split("\n\n")[1])
    print("\n".join(extra))
    return 0 if all(r.status == "MATCH" for r in rows) else 2


if __name__ == "__main__":
    raise SystemExit(main())
