"""Productivity stopwatch recorder and CSV summariser (T3 / P10.3).

Records manual vs tool timings on the same IPO and summarises only measured
rows from CSV using exact Decimal arithmetic (no invented or assumed numbers).
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

CSV_HEADERS = (
    "recorded_date",
    "operator",
    "ipo_name",
    "mode",
    "ai_mode",
    "stage",
    "elapsed_seconds",
    "fields_completed",
    "citations_verified",
    "exceptions_count",
    "status",
    "notes",
)
VALID_MODES = ("manual", "tool")
VALID_AI_MODES = ("n/a", "off", "local", "cloud", "hybrid", "auto", "replay")
VALID_STATUSES = ("MEASURED", "PARTIAL", "BLOCKED")


@dataclass(frozen=True)
class TimingRow:
    recorded_date: str
    operator: str
    ipo_name: str
    mode: str
    ai_mode: str
    stage: str
    elapsed_seconds: Decimal
    fields_completed: int
    citations_verified: int
    exceptions_count: int
    status: str
    notes: str


@dataclass(frozen=True)
class PairedSummary:
    ipo_name: str
    manual_seconds: Decimal
    tool_seconds: Decimal
    saved_seconds: Decimal
    speedup_ratio: Decimal | None


@dataclass(frozen=True)
class TimingSummary:
    rows: tuple[TimingRow, ...]
    totals_by_ipo_mode: dict[tuple[str, str], Decimal]
    paired_by_ipo: dict[str, PairedSummary]


def _parse_nonneg_decimal(value: object, field_name: str) -> Decimal:
    if isinstance(value, Decimal):
        dec = value
    elif isinstance(value, int):
        dec = Decimal(value)
    elif isinstance(value, str):
        try:
            dec = Decimal(value.strip())
        except InvalidOperation as exc:
            raise ValueError(f"Invalid {field_name}") from exc
    else:
        raise TypeError(f"{field_name} must be Decimal, int, or string")
    if not dec.is_finite() or dec < 0:
        raise ValueError(f"{field_name} must be finite and >= 0")
    return dec


def _parse_nonneg_int(value: object, field_name: str) -> int:
    if isinstance(value, bool):
        raise TypeError(f"{field_name} must be integer")
    try:
        parsed = int(str(value).strip())
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name}") from exc
    if parsed < 0:
        raise ValueError(f"{field_name} must be >= 0")
    return parsed


def record_timing(
    csv_path: Path,
    *,
    recorded_date: str,
    operator: str,
    ipo_name: str,
    mode: str,
    ai_mode: str,
    stage: str,
    elapsed_seconds: Decimal,
    fields_completed: int = 0,
    citations_verified: int = 0,
    exceptions_count: int = 0,
    status: str = "MEASURED",
    notes: str = "",
) -> TimingRow:
    """Validate and append one stopwatch measurement row to csv_path."""
    date.fromisoformat(recorded_date.strip())
    if not operator.strip() or not ipo_name.strip() or not stage.strip():
        raise ValueError("operator, ipo_name, and stage must be non-empty")
    if mode not in VALID_MODES:
        raise ValueError(f"mode must be one of {VALID_MODES}")
    if ai_mode not in VALID_AI_MODES:
        raise ValueError(f"ai_mode must be one of {VALID_AI_MODES}")
    if status not in VALID_STATUSES:
        raise ValueError(f"status must be one of {VALID_STATUSES}")
    seconds = _parse_nonneg_decimal(elapsed_seconds, "elapsed_seconds")
    fields_n = _parse_nonneg_int(fields_completed, "fields_completed")
    cites_n = _parse_nonneg_int(citations_verified, "citations_verified")
    exc_n = _parse_nonneg_int(exceptions_count, "exceptions_count")

    row = TimingRow(
        recorded_date=recorded_date.strip(),
        operator=operator.strip(),
        ipo_name=ipo_name.strip(),
        mode=mode,
        ai_mode=ai_mode,
        stage=stage.strip(),
        elapsed_seconds=seconds,
        fields_completed=fields_n,
        citations_verified=cites_n,
        exceptions_count=exc_n,
        status=status,
        notes=notes.strip(),
    )

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    write_header = not csv_path.exists() or csv_path.stat().st_size == 0
    with csv_path.open("a", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        if write_header:
            writer.writerow(CSV_HEADERS)
        writer.writerow(
            (
                row.recorded_date,
                row.operator,
                row.ipo_name,
                row.mode,
                row.ai_mode,
                row.stage,
                str(row.elapsed_seconds),
                row.fields_completed,
                row.citations_verified,
                row.exceptions_count,
                row.status,
                row.notes,
            )
        )
    return row


def summarise_csv(csv_path: Path) -> TimingSummary:
    """Read timing CSV and compute exact Decimal summaries for MEASURED rows."""
    if not csv_path.exists():
        return TimingSummary(rows=(), totals_by_ipo_mode={}, paired_by_ipo={})

    with csv_path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames is None or not set(CSV_HEADERS) <= set(reader.fieldnames):
            raise ValueError("Timing CSV missing required headers")
        rows: list[TimingRow] = []
        for raw in reader:
            mode = raw["mode"].strip()
            status = raw["status"].strip()
            if mode not in VALID_MODES:
                raise ValueError(f"Invalid mode in CSV: {mode}")
            if status not in VALID_STATUSES:
                raise ValueError(f"Invalid status in CSV: {status}")
            rows.append(
                TimingRow(
                    recorded_date=raw["recorded_date"].strip(),
                    operator=raw["operator"].strip(),
                    ipo_name=raw["ipo_name"].strip(),
                    mode=mode,
                    ai_mode=raw["ai_mode"].strip(),
                    stage=raw["stage"].strip(),
                    elapsed_seconds=_parse_nonneg_decimal(
                        raw["elapsed_seconds"], "elapsed_seconds"
                    ),
                    fields_completed=_parse_nonneg_int(raw["fields_completed"], "fields_completed"),
                    citations_verified=_parse_nonneg_int(
                        raw["citations_verified"], "citations_verified"
                    ),
                    exceptions_count=_parse_nonneg_int(raw["exceptions_count"], "exceptions_count"),
                    status=status,
                    notes=raw["notes"].strip(),
                )
            )

    measured_rows = [r for r in rows if r.status == "MEASURED"]
    totals: dict[tuple[str, str], Decimal] = {}
    for item in measured_rows:
        key = (item.ipo_name, item.mode)
        totals[key] = totals.get(key, Decimal(0)) + item.elapsed_seconds

    ipos = sorted({item.ipo_name for item in measured_rows})
    paired: dict[str, PairedSummary] = {}
    for ipo in ipos:
        if (ipo, "manual") in totals and (ipo, "tool") in totals:
            manual_s = totals[(ipo, "manual")]
            tool_s = totals[(ipo, "tool")]
            saved_s = manual_s - tool_s
            ratio = (manual_s / tool_s).quantize(Decimal("0.01")) if tool_s > 0 else None
            paired[ipo] = PairedSummary(
                ipo_name=ipo,
                manual_seconds=manual_s,
                tool_seconds=tool_s,
                saved_seconds=saved_s,
                speedup_ratio=ratio,
            )

    return TimingSummary(
        rows=tuple(rows),
        totals_by_ipo_mode=totals,
        paired_by_ipo=paired,
    )


def write_summary_md(summary: TimingSummary, out_path: Path) -> None:
    lines = [
        "# Productivity Timing Summary",
        "",
        "Only genuinely `MEASURED` stopwatch rows are summarised below.",
        "",
    ]
    if not summary.paired_by_ipo:
        lines.extend(
            [
                (
                    "- Status: **not measured** "
                    "(no paired `manual` + `tool` `MEASURED` runs recorded)."
                ),
                f"- Total rows in CSV: **{len(summary.rows)}**",
                "",
            ]
        )
    else:
        lines.extend(
            [
                "| IPO | Manual (s) | Tool (s) | Saved (s) | Speedup |",
                "| --- | ---: | ---: | ---: | ---: |",
            ]
        )
        for ipo, pair in summary.paired_by_ipo.items():
            ratio_txt = f"{pair.speedup_ratio}x" if pair.speedup_ratio is not None else "N/A"
            lines.append(
                f"| `{ipo}` | {pair.manual_seconds} | {pair.tool_seconds} | "
                f"{pair.saved_seconds} | {ratio_txt} |"
            )
        lines.append("")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Record and summarise productivity timings")
    sub = parser.add_subparsers(dest="cmd", required=True)

    rec = sub.add_parser("record", help="Append one timing measurement row")
    rec.add_argument("--csv", type=Path, required=True)
    rec.add_argument("--date", required=True, dest="recorded_date")
    rec.add_argument("--operator", required=True)
    rec.add_argument("--ipo", required=True, dest="ipo_name")
    rec.add_argument("--mode", choices=VALID_MODES, required=True)
    rec.add_argument("--ai-mode", choices=VALID_AI_MODES, default="n/a")
    rec.add_argument("--stage", default="total")
    rec.add_argument("--seconds", required=True, dest="elapsed_seconds")
    rec.add_argument("--fields", type=int, default=0, dest="fields_completed")
    rec.add_argument("--citations", type=int, default=0, dest="citations_verified")
    rec.add_argument("--exceptions", type=int, default=0, dest="exceptions_count")
    rec.add_argument("--status", choices=VALID_STATUSES, default="MEASURED")
    rec.add_argument("--notes", default="")

    summ = sub.add_parser("summary", help="Summarise measured timings from CSV")
    summ.add_argument("--csv", type=Path, required=True)
    summ.add_argument("--md-out", type=Path, default=None)
    summ.add_argument("--json-out", type=Path, default=None)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "record":
            row = record_timing(
                args.csv,
                recorded_date=args.recorded_date,
                operator=args.operator,
                ipo_name=args.ipo_name,
                mode=args.mode,
                ai_mode=args.ai_mode,
                stage=args.stage,
                elapsed_seconds=_parse_nonneg_decimal(args.elapsed_seconds, "elapsed_seconds"),
                fields_completed=args.fields_completed,
                citations_verified=args.citations_verified,
                exceptions_count=args.exceptions_count,
                status=args.status,
                notes=args.notes,
            )
            print(f"recorded ipo={row.ipo_name} mode={row.mode} seconds={row.elapsed_seconds}")
            return 0

        summary = summarise_csv(args.csv)
        if args.md_out is not None:
            write_summary_md(summary, args.md_out)
        if args.json_out is not None:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "rows": len(summary.rows),
                "paired": {
                    ipo: {
                        "manual_seconds": str(pair.manual_seconds),
                        "tool_seconds": str(pair.tool_seconds),
                        "saved_seconds": str(pair.saved_seconds),
                        "speedup_ratio": (
                            str(pair.speedup_ratio) if pair.speedup_ratio is not None else None
                        ),
                    }
                    for ipo, pair in summary.paired_by_ipo.items()
                },
            }
            args.json_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"rows={len(summary.rows)} paired={len(summary.paired_by_ipo)}")
        return 0
    except (ValueError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
