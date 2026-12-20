"""Generate the measured-results table in docs/KNOWN_LIMITATIONS.md from report files.

Usage:
    python tools/gen_limitations.py [--root PATH]

Reads `reports/scorecard.md`, `reports/evaluation_report.md`, `reports/quality_traps.md`,
`reports/bench/*.json`, and `reports/latency.json`. Missing inputs are rendered as
`not measured`. Rewrites only the block between `<!-- BEGIN_MEASURED_RESULTS -->` and
`<!-- END_MEASURED_RESULTS -->` in `docs/KNOWN_LIMITATIONS.md`.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BEGIN_MARKER = "<!-- BEGIN_MEASURED_RESULTS -->"
END_MARKER = "<!-- END_MEASURED_RESULTS -->"


def _read_text(path: Path) -> str | None:
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None


def _read_json(path: Path) -> Any:
    text = _read_text(path)
    if text is None:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _scorecard_row(scorecard: str | None, label_prefix: str) -> str:
    if not scorecard:
        return "not measured"
    for line in scorecard.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) >= 4 and cells[0].lower().startswith(label_prefix.lower()):
            return cells[2] or "not measured"
    return "not measured"


def _quality_traps_summary(traps_md: str | None) -> str:
    if not traps_md:
        return "not measured"
    total_m = re.search(r"Total SYNTHETIC traps executed:\s*\*\*(\d+)\*\*", traps_md)
    caught_m = re.search(r"Caught:\s*\*\*(\d+)\*\*", traps_md)
    if total_m and caught_m:
        return f"{caught_m.group(1)} of {total_m.group(1)}"
    return "not measured"


def _retrieval_summary(root: Path, eval_md: str | None) -> str:
    base_data = _read_json(root / "reports" / "bench" / "retrieval.json")
    rerank_data = _read_json(root / "reports" / "bench" / "retrieval_reranked.json")
    base_val = (
        base_data.get("overall_field_cases_all_pages", {}).get("recall_at_6")
        if isinstance(base_data, dict)
        else None
    )
    rerank_val = (
        rerank_data.get("overall_field_cases_all_pages", {}).get("recall_at_6")
        if isinstance(rerank_data, dict)
        else None
    )
    if base_val is not None and rerank_val is not None:
        return f"{base_val}; {rerank_val} after re-ranking"
    if base_val is not None:
        return str(base_val)
    if eval_md:
        m = re.search(r"overall_field_cases_all_pages\.recall_at_6`:\s*([0-9.]+)", eval_md)
        if m:
            return m.group(1)
    return "not measured"


def _hdb_summary(root: Path, eval_md: str | None) -> str:
    hdb = _read_json(root / "reports" / "bench" / "hdb_dev_misses.json")
    if isinstance(hdb, dict) and "hits" in hdb and "total" in hdb:
        hits = hdb["hits"]
        total = hdb["total"]
        annex_total = hdb.get("annex_a_total")
        if annex_total is not None:
            return (
                f"{hits} of {total} rows; "
                f"{hits} of {annex_total} rows that have a field in the dictionary"
            )
        return f"{hits} of {total} rows"
    if eval_md:
        hit_m = re.search(r"hdb_dev_misses\.json` · `hit_rate`:\s*(\d+)/(\d+)", eval_md)
        annex_m = re.search(
            r"hdb_dev_misses\.json` · `hit_rate_annex_a_only`:\s*(\d+)/(\d+)", eval_md
        )
        if hit_m and annex_m:
            return (
                f"{hit_m.group(1)} of {hit_m.group(2)} rows; "
                f"{annex_m.group(1)} of {annex_m.group(2)} rows that have a field in the dictionary"
            )
    return "not measured"


def _note_coverage_summary(eval_md: str | None, scorecard_md: str | None) -> str:
    if eval_md:
        in_section = False
        for line in eval_md.splitlines():
            if line.strip().startswith("## Note coverage"):
                in_section = True
                continue
            if in_section:
                if line.strip().startswith("## "):
                    break
                stripped = line.strip()
                if stripped:
                    if ":" in stripped:
                        return stripped.split(":", 1)[1].strip()
                    return stripped
    return _scorecard_row(scorecard_md, "Note-section coverage")


def _latency_summary(root: Path) -> str:
    data = _read_json(root / "reports" / "latency.json")
    if data is None:
        return "not measured"
    entries: list[dict[str, Any]]
    if isinstance(data, dict) and isinstance(data.get("runs"), list):
        entries = [e for e in data["runs"] if isinstance(e, dict)]
    elif isinstance(data, list):
        entries = [e for e in data if isinstance(e, dict)]
    elif isinstance(data, dict):
        entries = [data]
    else:
        return "not measured"
    if not entries:
        return "not measured"
    parts: list[str] = []
    has_real = False
    for entry in entries:
        total = entry.get("stages", {}).get("total")
        measured_on = str(entry.get("measured_on", "unknown"))
        if measured_on != "synthetic":
            has_real = True
        if total is not None:
            parts.append(f"{total} seconds (`measured_on: {measured_on}`)")
    if not parts:
        return "not measured"
    if not has_real:
        parts.append("not yet measured on a real offer document")
    return "; ".join(parts)


def build_table(root: Path) -> str:
    scorecard = _read_text(root / "reports" / "scorecard.md")
    eval_md = _read_text(root / "reports" / "evaluation_report.md")
    traps_md = _read_text(root / "reports" / "quality_traps.md")

    rows = [
        (
            "Mandatory fields found on the development document (Tonbo)",
            "95%",
            _scorecard_row(scorecard, "Mandatory-field hit rate"),
            "`reports/scorecard.md`",
        ),
        (
            "Page citation correct",
            "100%",
            _scorecard_row(scorecard, "Citation correctness (page)"),
            "`reports/scorecard.md`",
        ),
        (
            "Cell-level citation correct",
            "98%",
            _scorecard_row(scorecard, "Citation correctness (cell)"),
            "`reports/scorecard.md`",
        ),
        (
            "Planted traps caught (synthetic)",
            "100%",
            _quality_traps_summary(traps_md),
            "`reports/quality_traps.md`",
        ),
        (
            "Prompt-injection traps passed (synthetic)",
            "100%",
            _scorecard_row(scorecard, "Prompt-injection pass rate"),
            "`reports/scorecard.md`",
        ),
        (
            "Section retrieval, recall at 6, all field cases",
            "0.95",
            _retrieval_summary(root, eval_md),
            "`reports/evaluation_report.md`",
        ),
        (
            "Fields found on a second development document (HDB)",
            "none set",
            _hdb_summary(root, eval_md),
            "`reports/evaluation_report.md`",
        ),
        (
            "Note sections covered in the sample note",
            "90%",
            _note_coverage_summary(eval_md, scorecard),
            "`reports/evaluation_report.md`",
        ),
        (
            "Processing time, upload to four outputs",
            "none set",
            _latency_summary(root),
            "`reports/latency.json`",
        ),
        (
            "Time saved against manual work",
            "none set",
            _scorecard_row(scorecard, "Productivity"),
            "`reports/scorecard.md`",
        ),
    ]
    lines = [
        "| Measure | Target | Measured | Source |",
        "|---|---|---|---|",
    ]
    for measure, target, measured, source in rows:
        lines.append(f"| {measure} | {target} | {measured} | {source} |")
    return "\n".join(lines)


def update_limitations(root: Path = ROOT) -> bool:
    doc_path = root / "docs" / "KNOWN_LIMITATIONS.md"
    text = _read_text(doc_path)
    if text is None:
        raise FileNotFoundError(f"Missing {doc_path}")
    if BEGIN_MARKER not in text or END_MARKER not in text:
        raise ValueError(f"Markers {BEGIN_MARKER} / {END_MARKER} not found in {doc_path}")
    before, _, rest = text.partition(BEGIN_MARKER)
    _, _, after = rest.partition(END_MARKER)
    table = build_table(root)
    updated = f"{before}{BEGIN_MARKER}\n{table}\n{END_MARKER}{after}"
    if updated == text:
        return False
    doc_path.write_text(updated, encoding="utf-8")
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="Regenerate KNOWN_LIMITATIONS.md measured table")
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    changed = update_limitations(args.root)
    print("updated docs/KNOWN_LIMITATIONS.md" if changed else "docs/KNOWN_LIMITATIONS.md up to date")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
