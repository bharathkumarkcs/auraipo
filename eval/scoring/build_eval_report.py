"""Generate the evaluation report from bench, output, timing, and limitation files."""

from __future__ import annotations

import json
import re
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
OUT = REPORTS / "evaluation_report.md"
METRIC_WORDS = (
    "accuracy",
    "hit",
    "correct",
    "citation",
    "match",
    "precision",
    "recall",
)


def _numeric_metrics(value: object, prefix: str = "") -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            label = f"{prefix}.{key}" if prefix else str(key)
            if any(word in str(key).lower() for word in METRIC_WORDS) and isinstance(
                child, (int, Decimal, str)
            ):
                found.append((label, str(child)))
            found.extend(_numeric_metrics(child, label))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            found.extend(_numeric_metrics(child, f"{prefix}[{index}]"))
    return found


def _bench_rows() -> list[str]:
    rows: list[str] = []
    for path in sorted((REPORTS / "bench").glob("*.json")):
        try:
            metrics = _numeric_metrics(
                json.loads(path.read_text(encoding="utf-8"), parse_float=Decimal)
            )
        except (OSError, json.JSONDecodeError):
            continue
        rows.extend(
            f"- `{path.relative_to(ROOT).as_posix()}` · `{key}`: {value}" for key, value in metrics
        )
    return rows or ["- not measured"]


def _scorecard_rows() -> dict[str, str]:
    path = REPORTS / "scorecard.md"
    if not path.exists():
        return {}
    rows: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) > 3 and cells[0] not in {"Criterion", "---"}:
            rows[cells[0].lower()] = cells[2]
    return rows


def _note_coverage() -> str:
    from docx import Document

    summary = REPORTS / "sample_outputs/tonbo_real_candidate_draft_summary.json"
    if summary.exists():
        data = json.loads(summary.read_text(encoding="utf-8"))
        return (
            f"strict {data['sections_populated']} of {data['sections_total']} "
            f"({data['section_coverage']}%); with stated reasons "
            f"{data['sections_with_stated_reasons']} of {data['sections_total']} "
            f"({data['section_coverage_with_stated_reasons']}%)"
        )

    real = REPORTS / "sample_outputs/tonbo_real_candidate_draft_ic_note.docx"
    if real.exists():
        paths = [real]
    else:
        paths = sorted((REPORTS / "sample_outputs").glob("*.docx"))
    found: list[str] = []
    for path in paths:
        for paragraph in Document(path).paragraphs:
            match = re.search(r"Section coverage:\s*([0-9.]+%)", paragraph.text)
            if match:
                found.append(f"{path.name}: {match.group(1)}")
    return "; ".join(found) if found else "not measured"


def build_report() -> str:
    scorecard = _scorecard_rows()
    latency_path = REPORTS / "latency.json"
    latency = "not measured"
    productivity = "not measured"
    if latency_path.exists():
        raw = json.loads(latency_path.read_text(encoding="utf-8"), parse_float=Decimal)
        stages = raw.get("stages", {})
        latency = (
            "; ".join(f"{key}: {value} {raw.get('unit', '')}" for key, value in stages.items())
            or "not measured"
        )
        if raw.get("measured_on"):
            productivity = str(raw["measured_on"])
    traps_path = REPORTS / "quality_traps.md"
    traps = traps_path.read_text(encoding="utf-8") if traps_path.exists() else "not measured"
    limitations_path = REPORTS / "bench" / "unmapped_groups.md"
    limitations = (
        [
            line
            for line in limitations_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ][:20]
        if limitations_path.exists()
        else ["not measured"]
    )
    formula = scorecard.get("formula accuracy", "not measured")
    citation = (
        "; ".join(
            f"{key}: {value}" for key, value in scorecard.items() if "citation correctness" in key
        )
        or "not measured"
    )
    return "\n".join(
        [
            "# Evaluation Report",
            "",
            "## Bench measurements from files",
            *_bench_rows(),
            "",
            "## Formula test results",
            formula,
            "",
            "## Citation correctness",
            citation,
            "",
            "## Note coverage",
            _note_coverage(),
            "",
            "## Latency",
            latency,
            "",
            "## Productivity",
            productivity,
            "",
            "## Failure cases",
            *[
                line
                for line in traps.splitlines()
                if "MISSED" in line or "FAIL" in line or "CAUGHT" in line
            ],
            "",
            "## Known limitations",
            *limitations,
            "",
        ]
    )


def main() -> None:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(build_report(), encoding="utf-8")
    print(OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
