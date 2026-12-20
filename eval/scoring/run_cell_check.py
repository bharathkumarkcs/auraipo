"""Run the cell-level citation check on the Tonbo RHP and write reports/cell_citation_check.md."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from app.extract.financials import extract_financials  # noqa: E402
from app.reading.plumber_words import PlumberWords  # noqa: E402
from eval.extract.score_financials import (
    CROSS_CHECK_PAGE,
    PAGES,
    PDF,
    read_pages,
)  # noqa: E402
from eval.scoring.cell_check import CORRECT, UNCHECKED, WRONG, check_cells  # noqa: E402

OUT = ROOT / "reports" / "cell_citation_check.md"
JSON_OUT = ROOT / "eval" / "scoring" / "cell_check.json"


def main() -> int:
    pdf = Path(sys.argv[1]) if len(sys.argv) > 1 else PDF
    pages = (*PAGES, CROSS_CHECK_PAGE)
    result = extract_financials(read_pages(pdf, pages))
    reader = PlumberWords(str(pdf))
    words = {page: reader.words(page) for page in pages}
    results = check_cells(result.candidates, words)
    counts = Counter(r.outcome for r in results)
    checked = counts[CORRECT] + counts[WRONG]
    lines = [
        "# Cell-level citation check (Tonbo RHP)",
        "",
        "For each cited table cell the PDF words are read again: the number on the cited row that",
        "sits under the column header naming the value's period (month and year, or Fiscal/FY) is",
        "compared with the reported value. Independent of the extractor's column logic.",
        "",
        "| Cells cited | Checked | Correct | Wrong | Unchecked (no period header found) |",
        "|---:|---:|---:|---:|---:|",
        f"| {len(results)} | {checked} | {counts[CORRECT]} | {counts[WRONG]} | {counts[UNCHECKED]} |",
        "",
        f"Cell correctness (checked cells): **{counts[CORRECT]}/{checked}**"
        + (f" ({100 * counts[CORRECT] / checked:.2f}%)" if checked else ""),
        "",
    ]
    wrong = [r for r in results if r.outcome == WRONG]
    if wrong:
        lines += [
            "## Wrong cells",
            "",
            "| Field | Page | Period | Reported | Printed under header |",
            "|---|---:|---|---|---|",
        ]
        lines += [
            f"| {r.key} | {r.page} | {r.period_end} | {r.reported} | {r.printed} |"
            for r in wrong
        ]
        lines.append("")
    unchecked = [r for r in results if r.outcome == UNCHECKED]
    if unchecked:
        lines += ["## Unchecked cells", ""]
        lines += [f"- {r.key} page {r.page} period {r.period_end}" for r in unchecked]
        lines.append("")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    JSON_OUT.write_text(
        json.dumps(
            {
                "cited": len(results),
                "checked": checked,
                "correct": counts[CORRECT],
                "wrong": counts[WRONG],
                "unchecked": counts[UNCHECKED],
            },
            indent=1,
        ),
        encoding="utf-8",
    )
    print(
        f"cells={len(results)} correct={counts[CORRECT]} wrong={counts[WRONG]} "
        f"unchecked={counts[UNCHECKED]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
